# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import hashlib
import re
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import SQL, file_open
from lxml import etree

from .report_company import get_report_branches

# Whitespace-free SHA-256 of the follow-up email body shipped in 20.0.3.0.0
# (open credits, before the outstanding payments): a stored body with this
# fingerprint is unedited and may be replaced on upgrade.
FOLLOWUP_BODY_20_0_3 = '9895f7afba620a9bd54b58573cc6536415c9dc0bc604aed9d055116cddd67bc3'


class ResPartner(models.Model):
    """Inheriting res.partner"""
    _inherit = "res.partner"

    # Allow the /xlsx_report controller to stream the statement workbook.

    # Follow-up works per customer (commercial partner): its posted customer
    # invoices that are not (fully) paid, in the current company and its
    # selected branches. Computed, not stored: always up to date.
    invoice_list = fields.Many2many(
        'account.move', string="Open Invoices",
        compute='_compute_for_followup', search='_search_invoice_list')
    overdue_invoice_ids = fields.Many2many(
        'account.move', string="Overdue Invoices",
        compute='_compute_for_followup',
        help="Open invoices past their due date: the ones listed in the "
             "reminder letter and email.")
    followup_credit_ids = fields.Many2many(
        'account.move', string="Open Credits",
        compute='_compute_for_followup',
        help="Open credit notes of the customer: they reduce the amounts due "
             "and are listed as credits in the reminder.")
    followup_payment_line_ids = fields.Many2many(
        'account.move.line', string="Outstanding Payments",
        compute='_compute_for_followup',
        help="Receivable journal items of the customer not matched to an "
             "invoice yet (payments received in advance or not reconciled), "
             "dated up to today: they reduce the amounts due and are listed "
             "with the credits in the reminder.")
    total_due = fields.Monetary(compute='_compute_for_followup')
    next_reminder_date = fields.Date(compute='_compute_for_followup')
    total_overdue = fields.Monetary(compute='_compute_for_followup')
    followup_status = fields.Selection(
        selection=[('in_need_of_action', 'Reminder due'),
                   ('with_overdue_invoices', 'Overdue, waiting'),
                   ('no_action_needed', 'Up to date')],
        string='Follow-up Status', compute='_compute_for_followup',
        search='_search_followup_status',
        help="Reminder due: a level is reached and nothing was sent yet. "
             "Overdue, waiting: unpaid invoices, next level not reached yet. "
             "Up to date: nothing overdue.")
    followup_level_id = fields.Many2one(
        'followup.line', string='Last Follow-up Level', compute='_compute_for_followup',
        help="Most advanced follow-up level sent for the customer's open "
             "invoices (each invoice keeps its own level).")
    collector_id = fields.Many2one(
        'res.users', string="Credit Controller", company_dependent=True,
        domain="[('share', '=', False)]",
        help="Person who chases this customer's payments in the current "
             "company: gets the follow-up tasks (the salesperson when empty).")
    payment_promise_date = fields.Date(
        string="Will Pay By", company_dependent=True,
        help="The customer promised to pay by this date: no reminder until "
             "then; reminders resume if it passes unpaid.")
    followup_paused = fields.Boolean(
        string="Pause Follow-ups", company_dependent=True,
        help="No reminders for this customer in the current company.")
    followup_pause_reason = fields.Char(string="Pause Reason", company_dependent=True)
    reminder_plan_id = fields.Many2one(
        'account.followup', string="Follow-up", company_dependent=True,
        domain="[('company_id', '=', current_company_id)]",
        help="Follow-up levels this customer follows in the current company; "
             "empty: the company's default follow-up.")
    latest_followup_date = fields.Date(
        string='Latest Follow-up', copy=False, readonly=True,
        help="Date the last follow-up was sent to this customer.")

    warning_stage = fields.Float(string='Warning Amount',
                                 help="A warning message will appear once the "
                                      "selected customer is crossed warning "
                                      "amount. Set its value to 0.00 to"
                                      " disable this feature")
    blocking_stage = fields.Float(string='Blocking Amount',
                                  help="Cannot make sales once the selected "
                                       "customer is crossed blocking amount."
                                       "Set its value to 0.00 to disable "
                                       "this feature")
    due_amount = fields.Float(string="Total Sale",
                              compute="_compute_due_amount")
    active_limit = fields.Boolean("Active Credit Limit", default=False)

    enable_credit_limit = fields.Boolean(string="Credit Limit Enabled",
                                         compute="_compute_enable_credit_limit")
    # promises, follow-up history, payment behaviour
    payment_promise_ids = fields.One2many(
        'account.payment.promise', 'partner_id', string="Payment Promises",
        domain=lambda self: [('company_id', 'in', self.env.companies.ids)])
    followup_history_ids = fields.One2many(
        'account.followup.history', 'partner_id', string="Follow-up History",
        domain=lambda self: [('company_id', 'in', self.env.companies.ids)])
    promise_kept_rate = fields.Char(string="Promises Kept", compute='_compute_promise_kept_rate')
    paid_avg_days_late = fields.Float(
        string="Average Days Late", compute='_compute_payment_behaviour', digits=(16, 1),
        help="Over the invoices paid in the last 12 months: days between the due date and "
             "the payment (0 when paid on time).")
    paid_on_time_rate = fields.Float(string="Paid on Time (%)", compute='_compute_payment_behaviour',
                                     digits=(16, 0))
    last_payment_date = fields.Date(string="Last Payment", compute='_compute_payment_behaviour')
    pays_late = fields.Boolean(
        string="Usually Pays Late", compute='_compute_payment_behaviour', search='_search_pays_late',
        help="More than half of the invoices paid in the last 12 months (at least 3) were paid "
             "after their due date.")

    # ------------------------------------------------------------------
    # Follow-up: open invoices, status, levels
    # ------------------------------------------------------------------
    @api.model
    def _followup_invoice_domain(self):
        """Open customer invoices, as core's dashboard counts them
        (``account_journal_dashboard._get_open_sale_purchase_query``):
        posted, not paid or partially paid, in the current company and its
        selected branches."""
        return [
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('company_id', 'in',
             get_report_branches(self.env.company).ids),
        ]

    @api.model
    def _followup_payment_domain(self):
        """Open receivable journal items that are not customer invoices or
        credit notes: payments not matched yet, opening or other entries.
        Unreconciled as in core's ``_credit_debit_get``; dated up to today,
        so a post-dated cheque counts from its date (as Aged Receivable)."""
        return [
            ('parent_state', '=', 'posted'),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('reconciled', '=', False),
            ('amount_residual', '!=', 0.0),
            ('move_id.move_type', 'not in', ('out_invoice', 'out_refund')),
            ('date', '<=', fields.Date.context_today(self)),
            ('company_id', 'in',
             get_report_branches(self.env.company).ids),
        ]

    @api.model
    def _followup_outstanding_payments(self, partners):
        """Outstanding payments of the given commercial partners, in one
        search.

        :return: ``{commercial_partner_id: account.move.line recordset}``,
            sorted by date
        """
        lines = self.env['account.move.line'].search(
            self._followup_payment_domain()
            + [('partner_id.commercial_partner_id', 'in', partners.ids)],
            order='date, id')
        ids = defaultdict(list)
        for line in lines:
            ids[line.partner_id.commercial_partner_id.id].append(line.id)
        return {pid: lines.browse(lids) for pid, lids in ids.items()}

    @api.model
    def _followup_open_invoices(self, partners):
        """Open invoices of the given commercial partners, in one search.

        :return: ``{commercial_partner_id: account.move recordset}``,
            sorted by due date
        """
        moves = self.env['account.move'].search(
            self._followup_invoice_domain()
            + [('commercial_partner_id', 'in', partners.ids)],
            order='invoice_date_due, id')
        ids = defaultdict(list)
        for move in moves:
            ids[move.commercial_partner_id.id].append(move.id)
        return {pid: moves.browse(mids) for pid, mids in ids.items()}

    # ------------------------------------------------------------------
    # Reminder plan and steps: each invoice remembers the last step
    # sent; its next step is the following one of the customer's plan, due
    # once the invoice is that many days overdue.
    # ------------------------------------------------------------------
    def _reminder_plan(self):
        """Reminder plan of the customer in the current company: its own
        plan when set (and of this company), else the company default."""
        self.ensure_one()
        plan = self.reminder_plan_id
        if plan and plan.company_id == self.env.company:
            return plan
        return self.env['account.followup']._default_plan(self.env.company)

    def _get_followup_lines(self):
        """Steps of the customer's plan, by days overdue."""
        return self._reminder_plan().followup_line_ids.sorted('delay')

    @staticmethod
    def _invoice_next_step(invoice, steps):
        """Step that follows the last one sent for ``invoice`` (or the
        first step of the plan)."""
        current = invoice.reminder_step_id
        later = steps.filtered(lambda s: not current or s.delay > current.delay)
        return later[:1]

    @api.depends_context('company')
    def _compute_for_followup(self):
        """Open invoices and credits, totals (company currency), last step
        sent, next reminder date and status. One invoice search for all
        the records, the default plan read once."""
        today = fields.Date.context_today(self)
        commercial = self.filtered(
            lambda p: p.id and p == p.commercial_partner_id)
        open_invoices = self._followup_open_invoices(commercial)
        open_payments = self._followup_outstanding_payments(commercial)
        no_line = self.env['account.move.line']
        currency = self.env.company.currency_id
        no_move = self.env['account.move']
        plan_steps = {}
        default_plan = self.env['account.followup']._default_plan(self.env.company)
        for partner in self:
            invoices = open_invoices.get(partner.id, no_move) \
                if partner in commercial else no_move
            credits = invoices.filtered(lambda m: m.move_type == 'out_refund')
            payments = open_payments.get(partner.id, no_line) \
                if partner in commercial else no_line
            # open credit notes and outstanding payments reduce both totals
            # (their residual is negative); only invoices are overdue or
            # escalate. A payment entry has no residual on the move itself,
            # so payments are read from their journal items.
            credit_total = sum(credits.mapped('amount_residual_signed')) \
                + sum(payments.mapped('amount_residual'))
            total_due = total_overdue = 0.0
            overdue = no_move
            reminder = False
            last_step = self.env['followup.line']
            own = partner.reminder_plan_id
            plan = (own if own and own.company_id == self.env.company else default_plan) \
                if invoices else self.env['account.followup']
            if plan not in plan_steps:
                plan_steps[plan] = plan.followup_line_ids.sorted('delay')
            steps = plan_steps[plan]
            for move in invoices - credits:
                due = move.invoice_date_due or move.invoice_date
                total_due += move.amount_residual_signed
                if move.in_dispute:
                    # still owed, but neither overdue nor reminded
                    continue
                if due and due < today:
                    total_overdue += move.amount_residual_signed
                    overdue |= move
                if move.reminder_step_id and (not last_step or move.reminder_step_id.delay > last_step.delay):
                    last_step = move.reminder_step_id
                step = due and self._invoice_next_step(move, steps)
                if step:
                    step_date = due + timedelta(days=step.delay)
                    reminder = min(reminder, step_date) if reminder else step_date
            total_due += credit_total
            if overdue:
                total_overdue += credit_total
            covered = currency.compare_amounts(total_overdue, 0.0) <= 0
            waiting = partner._followup_on_hold(today)
            if partner.followup_paused:
                reminder = False
            elif waiting and reminder:
                reminder = max(reminder, partner.payment_promise_date + timedelta(days=1))
            if not overdue or covered:
                status = 'no_action_needed'
            elif reminder and reminder <= today and not waiting:
                status = 'in_need_of_action'
            else:
                status = 'with_overdue_invoices'
            partner.invoice_list = invoices
            partner.overdue_invoice_ids = overdue
            partner.followup_credit_ids = credits
            partner.followup_payment_line_ids = payments
            partner.total_due = total_due
            partner.total_overdue = total_overdue
            partner.next_reminder_date = reminder
            partner.followup_status = status
            partner.followup_level_id = last_step

    def _search_invoice_list(self, operator, value):
        """Customers with (``!= False``) or without (``= False``) open
        invoices in the current company."""
        if operator not in ('=', '!=') or value:
            raise UserError(_("Unsupported search on the open invoices."))
        customers = self.env['account.move'].search(
            self._followup_invoice_domain()).commercial_partner_id
        return [('id', 'in' if operator == '!=' else 'not in', customers.ids)]

    def _search_followup_status(self, operator, value):
        """Search on the computed status: only customers with open invoices
        can need action or have overdue invoices, so only those are
        computed (one invoice search)."""
        if operator not in ('=', '!=', 'in', 'not in'):
            raise UserError(_("Unsupported search on the follow-up status."))
        values = {value} if isinstance(value, str) else set(value or [])
        if operator in ('!=', 'not in'):
            values = {key for key, _label in self._fields[
                'followup_status'].selection} - values
        moves = self.env['account.move'].search(
            self._followup_invoice_domain())
        customers = moves.commercial_partner_id
        acting = customers.filtered(
            lambda p: p.followup_status != 'no_action_needed')
        matching = acting.filtered(lambda p: p.followup_status in values)
        if 'no_action_needed' in values:
            return ['|', ('id', 'in', matching.ids),
                    ('id', 'not in', acting.ids)]
        return [('id', 'in', matching.ids)]

    # ------------------------------------------------------------------
    # Follow-up escalation & sending
    # ------------------------------------------------------------------

    def _max_overdue_days(self):
        """Days the customer's oldest open invoice is past due (negative
        when nothing is due yet, 0 without open invoices)."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        dues = [move.invoice_date_due or move.invoice_date
                for move in self.invoice_list
                if move.move_type == 'out_invoice']
        dues = [due for due in dues if due]
        return (today - min(dues)).days if dues else 0

    def _followup_on_hold(self, today=None):
        """Reminders stopped for now: follow-ups paused, or a promised
        payment date not passed yet."""
        self.ensure_one()
        today = today or fields.Date.context_today(self)
        return bool(self.followup_paused or (
            self.payment_promise_date and self.payment_promise_date >= today))

    def _due_steps(self):
        """{invoice: step due now} for the customer's overdue invoices
        (none while the follow-ups are on hold)."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        if self._followup_on_hold(today):
            return {}
        steps = self._get_followup_lines()
        due_steps = {}
        for move in self.overdue_invoice_ids:
            step = self._invoice_next_step(move, steps)
            due = move.invoice_date_due or move.invoice_date
            if step and due and (today - due).days >= step.delay:
                due_steps[move] = step
        return due_steps

    def _get_next_followup_line(self):
        """Step to send now: the most advanced step due among the overdue
        invoices; nothing when open credits cover the overdue amount."""
        self.ensure_one()
        if not self.overdue_invoice_ids or self.env.company.currency_id.compare_amounts(
                self.total_overdue, 0.0) <= 0:
            return self.env['followup.line']
        steps = self.env['followup.line'].concat(self._due_steps().values())
        return steps.sorted('delay')[-1:] if steps else steps

    def _followup_letter_report(self):
        return self.env.ref(
            'base_accounting_kit.action_report_followup_letter',
            raise_if_not_found=False)

    def _followup_recipients(self):
        """Who receives the reminder: the customer's invoice address."""
        self.ensure_one()
        return self.browse(self.address_get(['invoice'])['invoice'])

    def _followup_files(self, step):
        """[(file name, bytes)] attached to the reminder of ``step``: the
        PDF of each overdue invoice (the one stored when the invoice was
        sent, else printed now) and the letter."""
        self.ensure_one()
        files = []
        if step.include_invoice_pdfs:
            invoice_report = self.env.ref('account.account_invoices', raise_if_not_found=False)
            for move in self.overdue_invoice_ids:
                stored = move.invoice_pdf_report_id
                if stored:
                    files.append((stored.name, stored.raw))
                elif invoice_report:
                    pdf = invoice_report.sudo()._render_qweb_pdf(invoice_report, move.ids)[0]
                    files.append((move._get_invoice_report_filename(), pdf))
        if step.include_letter:
            letter = self._followup_letter_report()
            if letter:
                pdf = letter.sudo()._render_qweb_pdf(letter, self.ids)[0]
                files.append((_("Reminder - %s.pdf", self.name), pdf))
        return files

    def _followup_email(self, step):
        """Subject, body and sender of the reminder email of ``step``,
        rendered from its template in the customer's language."""
        self.ensure_one()
        template = step.email_template_id or self.env.ref(
            'base_accounting_kit.mail_template_followup', raise_if_not_found=False)
        if not template:
            return {}
        values = template._generate_template(self.ids, ('subject', 'body_html', 'email_from'))[self.id]
        return {'subject': values.get('subject'), 'body': values.get('body_html'),
                'email_from': values.get('email_from')}

    def _send_followup(self, followup_line=None, email=None):
        """Send the due step: email the customer (with the step's files),
        create the task, log it in the chatter and mark the overdue
        invoices that reached a step. Shared by the send dialog (``email``
        holds what was edited there), the list action and the scheduled
        action. Returns {partner: 'email' | 'letter' | 'done'}; 'letter'
        when a letter is to print (the step prints one, or the customer
        has no email address)."""
        today = fields.Date.context_today(self)
        results = {}
        for partner in self:
            due_steps = partner._due_steps()
            line = followup_line or partner._get_next_followup_line()
            if not line:
                continue
            result = 'letter' if line.print_letter else 'done'
            if line.send_email:
                values = email
                if values is None:
                    recipients = partner._followup_recipients().filtered('email')
                    values = recipients and dict(
                        partner._followup_email(line), partner_ids=recipients.ids,
                        attachments=partner._followup_files(line))
                if values and values.get('partner_ids'):
                    partner.message_post(
                        body=values.get('body') or '', subject=values.get('subject'),
                        email_from=values.get('email_from') or None,
                        partner_ids=values['partner_ids'],
                        attachments=values.get('attachments') or [],
                        attachment_ids=values.get('attachment_ids') or [],
                        message_type='comment', subtype_xmlid='mail.mt_comment')
                    result = 'email' if result == 'done' else result
                else:
                    result = 'letter'
            if line.creates_task:
                partner.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=_("Follow-up: %s", line.name),
                    note=line.task_note or line.name,
                    user_id=(partner.collector_id or partner.user_id or self.env.user).id)
            # each overdue invoice moves on to its own due step, never past
            # the step sent
            for move, step in due_steps.items():
                if step.delay <= line.delay:
                    move.sudo().write({'reminder_step_id': step.id, 'reminder_step_date': today})
            partner.write({'latest_followup_date': today})
            partner.message_post(
                body=_("Follow-up '%(step)s' sent to %(partner)s.", step=line.name, partner=partner.name))
            self.env['account.followup.history'].sudo().create({
                'partner_id': partner.id, 'company_id': self.env.company.id, 'level_id': line.id,
                'channel': {'email': 'email', 'letter': 'letter'}.get(result, 'logged'),
                'overdue_amount': partner.total_overdue, 'user_id': self.env.user.id,
                'move_ids': [Command.set(partner.overdue_invoice_ids.ids or [m.id for m in due_steps])]})
            results[partner] = result
        return results

    def action_send_followup(self):
        """Follow-up form button: open the send dialog on the due step."""
        self.ensure_one()
        if not self._get_next_followup_line():
            raise UserError(_("No follow-up level is due for %s.", self.name))
        return {
            'type': 'ir.actions.act_window',
            'name': _("Send Follow-up"),
            'res_model': 'followup.dispatch',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_partner_id': self.id},
        }

    def action_send_due_followups(self):
        """Follow-up list action: send the due step to every selected
        customer without the dialog; a summary tells what was sent and the
        letters to print are downloaded as one PDF."""
        results = self._send_followup()
        emails = sum(1 for result in results.values() if result == 'email')
        letters = self.browse().concat(partner for partner, result in results.items() if result == "letter")
        others = len(results) - emails - len(letters)
        skipped = len(self) - len(results)
        parts = [_("%s sent by email", emails)]
        if letters:
            parts.append(_("%s letters to print", len(letters)))
        if others:
            parts.append(_("%s logged (the level sends no email)", others))
        if skipped:
            parts.append(_("%s skipped: nothing due or on hold", skipped))
        notification = {
            'type': 'success' if results else 'warning',
            'title': _("Follow-ups"),
            'message': ', '.join(parts) + '.',
            'sticky': bool(letters),
        }
        report = letters and self._followup_letter_report()
        if report:
            self.env.user._bus_send('simple_notification', notification)
            return report.report_action(letters)
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': notification}

    def action_print_followup_letter(self):
        """Manual button: print the reminder letter (PDF)."""
        self.ensure_one()
        report = self._followup_letter_report()
        if not report:
            raise UserError(_("The follow-up letter report is not available."))
        return report.report_action(self)

    @api.model
    def _refresh_followup_template(self):
        """Upgrade: the follow-up email template is a no-update record; when
        it still is a shipped body (the first one without the open credits,
        earlier, or the 20.0.3.0.0 one without the outstanding payments) and
        so not edited by the user, take the new body from the module file."""
        template = self.env.ref('base_accounting_kit.mail_template_followup',
                                raise_if_not_found=False)
        body = template and str(template.with_context(lang='en_US').body_html or '')
        if not body or 'followup_payment_line_ids' in body:
            return False
        original = 'followup_credit_ids' not in body and \
            'According to our records, the following invoices are still' in body
        shipped = hashlib.sha256(
            re.sub(r'\s+', '', body).encode()).hexdigest() == FOLLOWUP_BODY_20_0_3
        if not (original or shipped):
            return False
        with file_open('base_accounting_kit/data/mail_template_followup.xml', 'rb') as data:
            field = etree.parse(data).find(".//field[@name='body_html']")
        new_body = ''.join(etree.tostring(child, encoding='unicode') for child in field)
        template.with_context(lang='en_US').body_html = new_body
        return True

    @api.model
    def _refresh_statement_template(self):
        """Upgrade: the Balance Statement email template is a no-update
        record; when it still is the first body without the summary (not
        edited), take the new body from the module file."""
        template = self.env.ref('base_accounting_kit.mail_template_balance_statement',
                                raise_if_not_found=False)
        body = template and str(template.with_context(lang='en_US').body_html or '')
        if not body or 'statement_summary' in body or \
                'Please find attached the statement of your account with us.' not in body:
            return False
        with file_open('base_accounting_kit/data/mail_template_balance_statement.xml', 'rb') as data:
            field = etree.parse(data).find(".//field[@name='body_html']")
        template.with_context(lang='en_US').body_html = ''.join(
            etree.tostring(child, encoding='unicode') for child in field)
        return True

    @api.model
    def _carry_over_partner_levels(self):
        """Upgrade from the per-customer level (earlier versions): the overdue
        invoices that had reached the customer's level get it as their last
        step, then the old column is cleared (runs once)."""
        cr = self.env.cr
        cr.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'res_partner' "
                   "AND column_name = 'followup_level_id'")
        if not cr.fetchone():
            return 0
        cr.execute("SELECT id, followup_level_id FROM res_partner WHERE followup_level_id IS NOT NULL")
        rows = cr.fetchall()
        today = fields.Date.context_today(self)
        moved = 0
        for partner_id, level_id in rows:
            level = self.env['followup.line'].browse(level_id).exists()
            if not level:
                continue
            invoices = self.env['account.move'].sudo().search([
                ('commercial_partner_id', '=', partner_id), ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'), ('payment_state', 'in', ('not_paid', 'partial')),
                ('reminder_step_id', '=', False), ('invoice_date_due', '<=', today - timedelta(days=level.delay))])
            invoices.write({'reminder_step_id': level.id})
            moved += len(invoices)
        cr.execute("UPDATE res_partner SET followup_level_id = NULL WHERE followup_level_id IS NOT NULL")
        return moved

    @api.model
    def _cron_send_followups(self):
        """Scheduled action, per company with a reminder plan (its own
        plans, invoices and currency): send the due step to every customer
        whose overdue invoices reached one, for the plans with Daily
        Sending; a letter to print is left in the customer's chatter."""
        # a scheduled job covers every company, also those the job's user
        # is not set on
        companies = self.env['account.followup'].sudo().search([]).company_id
        for company in companies:
            partners = self.sudo().with_company(company).with_context(
                allowed_company_ids=[company.id])
            moves = partners.env['account.move'].search(
                partners._followup_invoice_domain())
            letter = partners._followup_letter_report()
            for partner in moves.commercial_partner_id.with_env(partners.env):
                if not partner._reminder_plan().daily_sending or not partner._get_next_followup_line():
                    continue
                results = partner._send_followup()
                if results.get(partner) == 'letter' and letter:
                    # nobody prints during the night: the letter waits in the chatter
                    pdf = letter._render_qweb_pdf(letter, partner.ids)[0]
                    partner.message_post(
                        body=_("Reminder letter to print and post."),
                        attachments=[(_("Reminder - %s.pdf", partner.name), pdf)])

    # ------------------------------------------------------------------
    # promises kept, payment behaviour, call outcome
    # ------------------------------------------------------------------
    def _compute_promise_kept_rate(self):
        Promise = self.env['account.payment.promise']
        counts = {(partner, state): count for partner, state, count in Promise._read_group(
            [('partner_id', 'in', self.ids), ('company_id', 'in', self.env.companies.ids),
             ('state', 'in', ('kept', 'broken'))], ['partner_id', 'state'], ['__count'])}
        for partner in self:
            kept = counts.get((partner, 'kept'), 0)
            closed = kept + counts.get((partner, 'broken'), 0)
            partner.promise_kept_rate = _("%(kept)s of %(closed)s kept", kept=kept, closed=closed) if closed else False

    @api.model
    def _payment_behaviour(self, partner_ids=None):
        """{commercial partner id: (paid, paid late, average days late,
        last payment date)} over the customer invoices paid in the last 12
        months. The payment date is the last matching of the invoice, or
        the date of a linked payment without entry (Odoo 20 registers those
        without matching the invoice)."""
        for model in ('account.move', 'account.move.line', 'account.partial.reconcile', 'account.payment'):
            self.env[model].flush_model()
        since = fields.Date.context_today(self) - relativedelta(months=12)
        partner_filter = SQL("AND m.commercial_partner_id = ANY(%s)", list(partner_ids)) if partner_ids else SQL()
        self.env.cr.execute(SQL("""
            WITH invoices AS (
                SELECT m.id, m.commercial_partner_id, m.invoice_date_due
                  FROM account_move m
                 WHERE m.move_type = 'out_invoice' AND m.state = 'posted'
                   AND m.payment_state IN ('paid', 'in_payment')
                   AND m.invoice_date_due IS NOT NULL
                   AND m.company_id = ANY(%(companies)s)
                   %(partner_filter)s
            ), dates AS (
                SELECT i.id AS move_id, p.max_date AS paid_on
                  FROM invoices i
                  JOIN account_move_line l ON l.move_id = i.id AND l.display_type = 'payment_term'
                  JOIN account_partial_reconcile p ON p.debit_move_id = l.id
                 UNION ALL
                SELECT i.id, pay.date
                  FROM invoices i
                  JOIN account_move__account_payment rel ON rel.invoice_id = i.id
                  JOIN account_payment pay ON pay.id = rel.payment_id
                 WHERE pay.move_id IS NULL AND pay.state NOT IN ('draft', 'canceled', 'rejected')
            ), paid AS (
                SELECT i.commercial_partner_id AS partner_id, i.invoice_date_due AS due,
                       MAX(d.paid_on) AS paid_on
                  FROM invoices i
                  JOIN dates d ON d.move_id = i.id
              GROUP BY i.id, i.commercial_partner_id, i.invoice_date_due
            )
            SELECT partner_id, COUNT(*), COUNT(*) FILTER (WHERE paid_on > due),
                   AVG(GREATEST(paid_on - due, 0)), MAX(paid_on)
              FROM paid
             WHERE paid_on >= %(since)s
          GROUP BY partner_id
        """, companies=self.env.companies.ids, partner_filter=partner_filter, since=since))
        return {row[0]: row[1:] for row in self.env.cr.fetchall()}

    @staticmethod
    def _is_late_payer(paid, late):
        return paid >= 3 and late * 2 > paid

    def _compute_payment_behaviour(self):
        stats = self._payment_behaviour(self.commercial_partner_id.ids) if self.ids else {}
        for partner in self:
            paid, late, avg_late, last = stats.get(partner.commercial_partner_id.id, (0, 0, 0.0, False))
            partner.paid_avg_days_late = float(avg_late or 0.0)
            partner.paid_on_time_rate = (paid - late) * 100.0 / paid if paid else 0.0
            partner.last_payment_date = last
            partner.pays_late = self._is_late_payer(paid, late)

    def _search_pays_late(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        late = [partner_id for partner_id, (paid, slow, _avg, _last) in self._payment_behaviour().items()
                if self._is_late_payer(paid, slow)]
        positive = (operator == '=') == value
        return [('commercial_partner_id', 'in' if positive else 'not in', late)]

    def action_record_call(self):
        """Follow-up form: the Call Outcome dialog for this customer."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _("Call Outcome"),
                'res_model': 'followup.call.outcome', 'views': [(False, 'form')], 'target': 'new',
                'context': {'default_partner_id': self.commercial_partner_id.id}}

    @api.depends('credit', 'debit')
    def _compute_due_amount(self):
        """Compute function to compute the due amount with the
         credit and debit amount"""
        for rec in self:
            rec.due_amount = rec.credit - rec.debit

    def _compute_enable_credit_limit(self):
        """ Check credit limit is enabled in account settings """
        params = self.env['ir.config_parameter'].sudo()
        customer_credit_limit = params.get_bool('customer_credit_limit',
                                                 default=False)
        for rec in self:
            rec.enable_credit_limit = True if customer_credit_limit else False

    @api.constrains('warning_stage', 'blocking_stage')
    def constrains_warning_stage(self):
        """Constrains functionality used to indicate or raise an
        UserError"""
        for rec in self:
            if rec.active_limit and rec.enable_credit_limit:
                if rec.warning_stage >= rec.blocking_stage:
                    if rec.blocking_stage > 0:
                        raise UserError(_(
                            "Warning amount should be less than Blocking amount"))

    # customer statement

    customer_report_ids = fields.Many2many(
        'account.move',
        compute='_compute_customer_report_ids',
        help='Partner Invoices related to Customer')
    vendor_statement_ids = fields.Many2many(
        'account.move',
        compute='_compute_vendor_statement_ids',
        help='Partner Bills related to Vendor')
    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id.id,
        help="currency related to Customer or Vendor")

    def _compute_customer_report_ids(self):
        """ For computing 'invoices' of partner (none for a contact not
        saved yet) """
        for rec in self:
            rec.customer_report_ids = self.env['account.move'].search(
                [('partner_id', '=', rec._origin.id),
                 ('move_type', '=', 'out_invoice'),
                 ('payment_state', '!=', 'paid'),
                 ('state', '=', 'posted')]) if rec._origin.id else False

    def _compute_vendor_statement_ids(self):
        """ For computing 'bills' of partner (none for a contact not saved
        yet) """
        for rec in self:
            rec.vendor_statement_ids = self.env['account.move'].search(
                [('partner_id', '=', rec._origin.id),
                 ('move_type', '=', 'in_invoice'),
                 ('payment_state', '!=', 'paid'),
                 ('state', '=', 'posted')]) if rec._origin.id else False

    def action_open_followup(self):
        """The customer's follow-up screen (contact form tab)."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'res.partner',
                'res_id': self.commercial_partner_id.id, 'name': _("Customer Follow-up"),
                'views': [(self.env.ref('base_accounting_kit.res_partner_followup_view_form').id, 'form')]}

    def action_open_balance_statement(self):
        """Statement tab: the Balance Statement of this customer (or vendor,
        with ``statement_type`` in the context) for the current fiscal year."""
        self.ensure_one()
        partner_type = self.env.context.get('statement_type', 'customer')
        action = self.env['ir.actions.actions']._for_xml_id(
            'base_accounting_kit.action_dynamic_balance_statement')
        action['params'] = {
            'model': 'account.dynamic.report.balance_statement',
            'options': {'partner_ids': self.commercial_partner_id.ids,
                        'partner_type': partner_type},
        }
        return action

    def action_email_statement(self):
        """Statement tab: choose the period, then the mail composer."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Email Statement"),
            'res_model': 'balance.statement.mailing',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_partner_id': self.commercial_partner_id.id,
                        'default_partner_type': self.env.context.get('statement_type', 'customer')},
        }
