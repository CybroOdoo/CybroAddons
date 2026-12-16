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
import logging

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

STEP = {'days': 'days', 'weeks': 'weeks', 'months': 'months', 'years': 'years'}


class RecurringPayments(models.Model):
    """Recurring template (Accounting > Configuration > Recurring
    Templates): a journal entry or a payment created on each
    date of the schedule. Each date is handled once (a Done or Skipped run
    in the history); a failure is logged on the run with an activity for
    the responsible person, and the other templates go on."""
    _name = 'account.recurring.payments'
    _description = 'Accounting Recurring Payment'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name')
    document_kind = fields.Selection(
        [('entry', 'Journal Entry'), ('payment', 'Payment')], string='Creates',
        required=True, default='entry', tracking=True)
    payment_direction = fields.Selection(
        [('outbound', 'Pay'), ('inbound', 'Receive')], string='Payment',
        default='outbound', tracking=True)
    debit_account = fields.Many2one('account.account', 'Debit Account')
    credit_account = fields.Many2one('account.account', 'Credit Account')
    journal_id = fields.Many2one('account.journal', 'Journal', required=True)
    analytic_account_id = fields.Many2one('account.analytic.account',
                                          'Analytic Account')
    date = fields.Date('Starting Date', required=True,
                       default=fields.Date.context_today)
    next_date = fields.Date('Next Schedule', compute='_compute_next_date',
                            readonly=True, copy=False)
    recurring_period = fields.Selection(selection=[('days', 'Days'),
                                                   ('weeks', 'Weeks'),
                                                   ('months', 'Months'),
                                                   ('years', 'Years')],
                                        store=True, required=True)
    amount = fields.Float('Amount')
    description = fields.Text('Description')
    state = fields.Selection(selection=[('draft', 'Draft'),
                                        ('running', 'Running')],
                             default='draft', string='Status', tracking=True)
    journal_state = fields.Selection(selection=[('draft', 'Unposted'),
                                                ('posted', 'Posted')],
                                     required=True, default='draft',
                                     string='Generate Journal As')
    recurring_interval = fields.Integer('Recurring Interval', default=1)
    partner_id = fields.Many2one('res.partner', 'Partner')
    pay_time = fields.Selection(selection=[('pay_now', 'Pay Directly'),
                                           ('pay_later', 'Pay Later')],
                                store=True, required=True, default='pay_now')
    company_id = fields.Many2one('res.company',
                                 default=lambda l: l.env.company.id)
    user_id = fields.Many2one('res.users', string='Responsible',
                              default=lambda self: self.env.user,
                              domain="[('share', '=', False)]",
                              help="Gets an activity when a run fails.")
    recurring_lines = fields.One2many('account.recurring.entries.line', 'tmpl_id')
    run_ids = fields.One2many('account.recurring.run', 'template_id', string='History')
    document_count = fields.Integer(compute='_compute_document_count')
    last_run_failed = fields.Boolean(compute='_compute_last_run_failed', store=True,
                                     string='Last Run Failed')

    @api.constrains('document_kind', 'debit_account', 'credit_account', 'partner_id', 'journal_id')
    def _check_document_kind(self):
        for rec in self:
            if rec.document_kind == 'entry' and not (rec.debit_account and rec.credit_account):
                raise ValidationError(_("A recurring journal entry needs a debit and a credit account."))
            if rec.document_kind == 'payment':
                if not rec.partner_id:
                    raise ValidationError(_("A recurring payment needs a partner."))
                if rec.journal_id.type not in ('bank', 'cash'):
                    raise ValidationError(_("A recurring payment needs a bank or cash journal."))

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        """Onchange partner field for updating the credit account value"""
        if self.document_kind == 'entry' and self.partner_id.property_account_payable_id:
            self.credit_account = self.partner_id.property_account_payable_id

    # ------------------------------------------------------------------
    # Schedule
    # ------------------------------------------------------------------
    def _occurrence(self, index):
        """Date number ``index`` (0 = the starting date) of the schedule,
        counted from the starting date so month ends do not drift: started
        on 31 January, monthly gives 28 February, 31 March, 30 April."""
        interval = (self.recurring_interval or 1) * index
        return self.date + relativedelta(**{STEP[self.recurring_period]: interval})

    def _schedule(self, until, since=None):
        """Dates of the schedule from the starting date (or ``since``) up
        to ``until``."""
        self.ensure_one()
        dates, index = [], 0
        while self.date:
            date = self._occurrence(index)
            if date > until:
                break
            if not since or date >= since:
                dates.append(date)
            index += 1
        return dates

    def _handled_dates(self):
        return {run.date for run in self.run_ids if run.state in ('done', 'skipped')}

    def _next_open_date(self):
        """First date of the schedule not done or skipped yet."""
        self.ensure_one()
        if not self.date:
            return False
        handled, index = self._handled_dates(), 0
        while self._occurrence(index) in handled:
            index += 1
        return self._occurrence(index)

    @api.depends('date', 'recurring_period', 'recurring_interval', 'run_ids.state', 'run_ids.date')
    def _compute_next_date(self):
        for rec in self:
            rec.next_date = rec._next_open_date() if rec.date and rec.recurring_period else False

    @api.depends('run_ids.state')
    def _compute_last_run_failed(self):
        for rec in self:
            last = rec.run_ids.sorted(lambda r: (r.date, r.id))[-1:]
            rec.last_run_failed = last.state == 'failed'

    def _compute_document_count(self):
        for rec in self:
            rec.document_count = len(rec.run_ids.move_id) + len(rec.run_ids.payment_id)

    # ------------------------------------------------------------------
    # Documents
    # ------------------------------------------------------------------
    def _code(self, date):
        return '%s/%s' % (self.id, date)

    def _create_entry(self, date, document_date):
        analytic = {str(self.analytic_account_id.id): 100} if self.analytic_account_id else False
        move = self.env['account.move'].create({
            'date': document_date,
            'recurring_ref': self._code(date),
            'company_id': self.company_id.id,
            'journal_id': self.journal_id.id,
            'ref': self.name,
            'narration': self.description or _('Recurring entry'),
            'line_ids': [
                fields.Command.create({'account_id': self.credit_account.id,
                                       'partner_id': self.partner_id.id, 'credit': self.amount,
                                       'analytic_distribution': analytic}),
                fields.Command.create({'account_id': self.debit_account.id,
                                       'partner_id': self.partner_id.id, 'debit': self.amount,
                                       'analytic_distribution': analytic})],
        })
        if self.journal_state == 'posted':
            move.action_post()
        return {'move_id': move.id}

    def _create_payment(self, date, document_date):
        payment = self.env['account.payment'].create({
            'payment_type': self.payment_direction,
            'partner_type': 'customer' if self.payment_direction == 'inbound' else 'supplier',
            'partner_id': self.partner_id.id,
            'amount': self.amount,
            'journal_id': self.journal_id.id,
            'date': document_date,
            'memo': self.name,
            'company_id': self.company_id.id,
        })
        if self.journal_state == 'posted':
            payment.action_post()
            payment.move_id.recurring_ref = self._code(date)
        return {'payment_id': payment.id}

    def _run_date(self, date, document_date=None, raise_error=False):
        """Create the document of ``date`` (dated ``document_date``) and
        record the run. A failure is recorded as a Failed run with a
        chatter note and an activity, or raised when ``raise_error``."""
        self.ensure_one()
        Run = self.env['account.recurring.run']
        run = self.run_ids.filtered(lambda r: r.date == date)[:1]
        try:
            with self.env.cr.savepoint():
                create = self._create_payment if self.document_kind == 'payment' else self._create_entry
                values = create(date, document_date or date)
        except Exception as error:  # a broken template must not stop the others
            if raise_error:
                raise
            message = str(error)
            _logger.warning("Recurring template %s, %s: %s", self.id, date, message)
            values = {'state': 'failed', 'error': message, 'move_id': False, 'payment_id': False}
            if run:
                run.write(values)
            else:
                run = Run.create(dict(values, template_id=self.id, date=date))
            self.message_post(body=_("The run of %(date)s failed: %(error)s", date=date, error=message))
            self._notify_failure(date, message)
            return run
        values.update({'state': 'done', 'error': False})
        if run:
            run.write(values)
        else:
            run = Run.create(dict(values, template_id=self.id, date=date))
        return run

    def _notify_failure(self, date, message):
        activity_type = self.env.ref('mail.mail_activity_data_todo')
        summary = _("Recurring run failed")
        if self.activity_ids.filtered(lambda a: a.activity_type_id == activity_type
                                      and a.summary == summary):
            return  # already told
        self.activity_schedule(
            'mail.mail_activity_data_todo', summary=summary,
            note=_("%(date)s: %(error)s", date=date, error=message),
            user_id=(self.user_id or self.create_uid).id)

    @api.model
    def _cron_generate_entries(self):
        """Create the documents of the running templates for every date of
        their schedule up to today not done or skipped yet; each template
        on its own (a failure is logged, the others go on)."""
        today = fields.Date.context_today(self)
        for rec in self.search([('state', '=', 'running')]):
            handled = rec._handled_dates()
            for date in rec._schedule(today):
                if date not in handled:
                    rec._run_date(date)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def action_run_next(self):
        """Create the next open date's document now, dated today."""
        self.ensure_one()
        date = self._next_open_date()
        run = self._run_date(date, fields.Date.context_today(self), raise_error=True)
        self.message_post(body=_("Run of %s created early.", date))
        return run.action_open_document()

    def action_skip_next(self):
        """Mark the next open date as skipped (nothing created)."""
        for rec in self:
            date = rec._next_open_date()
            run = rec.run_ids.filtered(lambda r: r.date == date)
            values = {'state': 'skipped', 'error': False}
            if run:
                run.write(values)
            else:
                self.env['account.recurring.run'].create(dict(values, template_id=rec.id, date=date))
            rec.message_post(body=_("Run of %s skipped.", date))
        return True

    def action_view_documents(self):
        self.ensure_one()
        if self.document_kind == 'payment':
            return {'type': 'ir.actions.act_window', 'res_model': 'account.payment',
                    'name': _('Payments'), 'domain': [('id', 'in', self.run_ids.payment_id.ids)],
                    'views': [(False, 'list'), (False, 'form')]}
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                'name': _('Journal Entries'), 'domain': [('id', 'in', self.run_ids.move_id.ids)],
                'views': [(False, 'list'), (False, 'form')]}

    @api.model
    def _align_runs_to_schedule(self):
        """Upgrade: runs made when each date was the previous one plus an
        interval (dates drifting to the 28th after a short month) move to
        the date of the same rank in the schedule counted from the start,
        so those months are not run a second time. Idempotent."""
        for rec in self.search([('date', '!=', False), ('recurring_period', '!=', False)]):
            if not rec.run_ids:
                continue
            last = max(rec.run_ids.mapped('date'))
            step = {STEP[rec.recurring_period]: rec.recurring_interval or 1}
            dates = set(rec.run_ids.mapped('date'))
            old, index = rec.date, 0
            while old <= last:
                new = rec._occurrence(index)
                run = rec.run_ids.filtered(lambda r, day=old: r.date == day)
                if old != new and run and new not in dates:
                    run.date = new
                    dates.discard(old)
                    dates.add(new)
                old += relativedelta(**step)
                index += 1

    @api.model
    def _link_old_runs(self):
        """Upgrade: a Done run for each entry created before the run history (their
        ``recurring_ref`` is "<template id>/<date>")."""
        # the new Responsible field was filled by the upgrade user (OdooBot):
        # the template's creator instead, or nobody
        root = self.env.ref('base.user_root')
        for template in self.search([('user_id', '=', root.id)]):
            template.user_id = template.create_uid if template.create_uid != root else False
        moves = self.env['account.move'].search([('recurring_ref', '=like', '%/%')])
        templates = self.search([]).with_context(active_test=False)
        known = {(run.template_id.id, run.date) for run in templates.run_ids}
        values = []
        for move in moves:
            template_id, _sep, day = move.recurring_ref.partition('/')
            if not template_id.isdigit() or int(template_id) not in templates.ids:
                continue
            date = fields.Date.to_date(day)
            if (int(template_id), date) in known:
                continue
            known.add((int(template_id), date))
            values.append({'template_id': int(template_id), 'date': date, 'state': 'done',
                           'move_id': move.id})
        self.env['account.recurring.run'].create(values)
        return len(values)


class AccountRecurringRun(models.Model):
    """One date of a recurring template: done (with its entry or
    payment), skipped or failed (with the error)."""
    _name = 'account.recurring.run'
    _description = 'Recurring Template Run'
    _order = 'date desc, id desc'

    template_id = fields.Many2one('account.recurring.payments', required=True,
                                  ondelete='cascade', index=True)
    company_id = fields.Many2one(related='template_id.company_id', store=True)
    date = fields.Date(string='Scheduled Date', required=True)
    state = fields.Selection([('done', 'Done'), ('skipped', 'Skipped'), ('failed', 'Failed')],
                             string='Status', required=True, default='done')
    move_id = fields.Many2one('account.move', string='Journal Entry', ondelete='set null')
    payment_id = fields.Many2one('account.payment', string='Payment', ondelete='set null')
    error = fields.Text(string='Error')

    _date_unique = models.Constraint('unique (template_id, date)',
                                     'A date of a recurring template is run once.')

    def action_open_document(self):
        self.ensure_one()
        record = self.payment_id or self.move_id
        return record and {'type': 'ir.actions.act_window', 'res_model': record._name,
                           'res_id': record.id, 'views': [(False, 'form')]}
