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
import re
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import SQL, date_utils, format_amount

from .report_company import get_report_branches

PERIOD_MONTHS = {'month': 1, 'quarter': 3, 'year': 12}


class AccountTaxPeriod(models.Model):
    """A tax period of a company: the tax items of the period,
    counted like the Tax Report, are moved off the tax accounts into one
    amount to pay (Tax Payable) or to get back (Tax Receivable) by a
    journal entry; optionally the Tax Return Lock Date follows. Reopen
    reverses the entry. Tax items posted later in a closed period are
    taken by the next closing."""
    _name = 'account.tax.period'
    _description = 'Tax Period'
    _inherit = ['mail.thread']
    _order = 'date_from desc'
    _mail_post_access = 'read'

    name = fields.Char(compute='_compute_name', store=True, readonly=False,
                       required=True, precompute=True)
    period_length = fields.Selection(
        [('month', 'Month'), ('quarter', 'Quarter'), ('year', 'Year')],
        string="Length", default='quarter', required=True)
    date_from = fields.Date(string="Start Date", required=True)
    date_to = fields.Date(string="End Date", required=True,
                          compute='_compute_date_to', store=True,
                          readonly=False, precompute=True)
    company_id = fields.Many2one(
        'res.company', string="Company", required=True,
        default=lambda self: self.env.company.root_id,
        domain="[('parent_id', '=', False)]")
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection([('open', 'Open'), ('closed', 'Closed')],
                             string="Status", default='open', required=True,
                             readonly=True, copy=False, tracking=True)
    journal_id = fields.Many2one(
        'account.journal', string="Journal", check_company=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self.env['account.journal'].search([
            ('company_id', '=', self.env.company.root_id.id),
            ('type', '=', 'general')], limit=1))
    payable_account_id = fields.Many2one(
        'account.account', string="Tax Payable Account", check_company=True,
        domain="[('account_type', 'in', ('liability_current', 'liability_payable'))]",
        help="Receives the net tax when more tax was collected than can be "
             "deducted.")
    receivable_account_id = fields.Many2one(
        'account.account', string="Tax Receivable Account", check_company=True,
        domain="[('account_type', 'in', ('asset_current', 'asset_receivable'))]",
        help="Receives the net tax when more tax can be deducted than was "
             "collected.")
    lock_tax_entries = fields.Boolean(
        string="Lock tax entries", default=True,
        help="Closing sets the Tax Return Lock Date to the end of the period.")
    move_id = fields.Many2one('account.move', string="Closing Entry",
                              readonly=True, copy=False)
    closed_on = fields.Datetime(readonly=True, copy=False)
    tax_lock_before = fields.Date(readonly=True, copy=False)

    collected_amount = fields.Monetary(compute='_compute_amounts',
                                       string="Tax Collected")
    deductible_amount = fields.Monetary(compute='_compute_amounts',
                                        string="Tax Deductible")
    net_amount = fields.Monetary(
        compute='_compute_amounts', string="Net Tax",
        help="Positive: to pay; negative: to get back.")
    summary_html = fields.Html(compute='_compute_amounts', sanitize=False)
    late_count = fields.Integer(compute='_compute_amounts')
    draft_count = fields.Integer(compute='_compute_amounts')

    # names given by _period_name (a name typed by the user is kept)
    _auto_name = re.compile(r'Q[1-4] \d{4}|\d{4}|\w{3} \d{4}( – \w{3} \d{4})?')

    @api.depends('date_from', 'date_to')
    def _compute_name(self):
        """Follows the dates while the name is an automatic one (e.g. the
        length changed from Quarter to Month)."""
        for period in self:
            if period.date_from and period.date_to and \
                    (not period.name or self._auto_name.fullmatch(period.name)):
                period.name = period._period_name(period.date_from, period.date_to)

    @staticmethod
    def _period_name(date_from, date_to):
        if date_from.day == 1 and date_to == date_utils.end_of(date_from, 'month'):
            return date_from.strftime('%b %Y')
        if date_from.day == 1 and date_from.month in (1, 4, 7, 10) \
                and date_to == date_utils.end_of(date_from, 'quarter'):
            return 'Q%s %s' % ((date_from.month - 1) // 3 + 1, date_from.year)
        if date_from == date_from.replace(month=1, day=1) \
                and date_to == date_from.replace(month=12, day=31):
            return str(date_from.year)
        return '%s – %s' % (date_from.strftime('%b %Y'), date_to.strftime('%b %Y'))

    @api.depends('date_from', 'period_length')
    def _compute_date_to(self):
        for period in self:
            if period.date_from and period.state == 'open':
                period.date_to = period.date_from + relativedelta(
                    months=PERIOD_MONTHS[period.period_length], days=-1)

    @api.constrains('date_from', 'date_to', 'company_id')
    def _check_dates(self):
        for period in self:
            if period.date_to < period.date_from:
                raise ValidationError(_("The end date must be after the start date."))
            overlap = self.search([
                ('id', '!=', period.id), ('company_id', '=', period.company_id.id),
                ('date_from', '<=', period.date_to), ('date_to', '>=', period.date_from)],
                limit=1)
            if overlap:
                raise ValidationError(_("%(period)s overlaps the tax period %(other)s.",
                                        period=period.name, other=overlap.name))

    def write(self, vals):
        if {'date_from', 'date_to', 'period_length', 'company_id'} & set(vals) \
                and self.filtered(lambda p: p.state == 'closed'):
            raise UserError(_("Reopen the tax period to change its dates."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_open_only(self):
        if self.filtered(lambda p: p.state == 'closed'):
            raise UserError(_("Reopen a tax period before deleting it."))

    # ------------------------------------------------------------------
    # Tax items of the period
    # ------------------------------------------------------------------
    def _base_domain(self):
        """Posted tax items to clear, counted like the Tax Report (taxes
        based on payment when paid)."""
        return Domain([
            ('company_id', 'in', get_report_branches(self.company_id).ids),
            ('parent_state', '=', 'posted'),
            ('tax_repartition_line_id.use_in_tax_closing', '=', True),
        ]) & self.env['account.move.line']._get_tax_exigible_domain()

    def _tax_item_domain(self):
        """The tax items of the period, plus items posted after the
        previous closing in an earlier, already closed period."""
        self.ensure_one()
        base = self._base_domain()
        period = base & Domain([('date', '>=', self.date_from), ('date', '<=', self.date_to)])
        late = self._late_domain(base)
        return period | late if late else period

    def _late_domain(self, base):
        """Items dated before the period, in the range already covered by
        tax periods, created after the last closing before this period."""
        previous = self.search([
            ('company_id', '=', self.company_id.id), ('state', '=', 'closed'),
            ('date_to', '<', self.date_from), ('id', '!=', self.id)],
            order='date_to desc', limit=1)
        if not previous.closed_on:
            return False
        first = self.search([('company_id', '=', self.company_id.id)],
                            order='date_from', limit=1)
        # Compared to the microsecond in SQL: the ORM compares datetimes to
        # the whole second, which misses items posted in the second of the
        # closing.
        self.env['account.move.line'].flush_model(['date', 'create_date'])
        self.env.cr.execute(SQL(
            "SELECT id FROM account_move_line WHERE date >= %s AND date < %s AND create_date > %s",
            first.date_from, self.date_from, previous.closed_on))
        ids = [row[0] for row in self.env.cr.fetchall()]
        return base & Domain('id', 'in', ids) if ids else False

    def _draft_domain(self):
        """Draft entries with taxes in the period or in an earlier one."""
        first = self.search([('company_id', '=', self.company_id.id)],
                            order='date_from', limit=1)
        return [('company_id', 'in', get_report_branches(self.company_id).ids),
                ('state', '=', 'draft'),
                ('date', '>=', min(first.date_from or self.date_from, self.date_from)),
                ('date', '<=', self.date_to),
                ('line_ids', 'any', ['|', ('tax_line_id', '!=', False),
                                     ('tax_ids', '!=', False)])]

    def _account_balances(self):
        """{account: {'collected', 'deductible', 'balance'}} of the tax
        items to clear (collected / deductible from the tax's type)."""
        self.ensure_one()
        result = defaultdict(lambda: {'collected': 0.0, 'deductible': 0.0, 'balance': 0.0})
        groups = self.env['account.move.line']._read_group(
            self._tax_item_domain(), ['account_id', 'tax_line_id', 'group_tax_id'],
            ['balance:sum'])
        for account, tax, group, balance in groups:
            use = tax.type_tax_use if tax.type_tax_use != 'none' else group.type_tax_use
            row = result[account]
            row['balance'] += balance
            if use == 'purchase':
                row['deductible'] += balance
            else:
                row['collected'] -= balance
        return result

    @api.depends('date_from', 'date_to', 'company_id', 'state')
    def _compute_amounts(self):
        for period in self:
            if not (period.date_from and period.date_to and period.company_id) \
                    or not isinstance(period.id, int):
                period.update({'collected_amount': 0.0, 'deductible_amount': 0.0,
                               'net_amount': 0.0, 'summary_html': False,
                               'late_count': 0, 'draft_count': 0})
                continue
            if period.state == 'closed':
                # what the closing entry cleared
                balances = defaultdict(lambda: {'collected': 0.0, 'deductible': 0.0, 'balance': 0.0})
                for line in period.move_id.line_ids:
                    if line.account_id in (period.payable_account_id, period.receivable_account_id) \
                            and line.name == period._net_label():
                        continue
                    balances[line.account_id]['balance'] -= line.balance
                late = 0
            else:
                balances = period._account_balances()
                late_domain = period._late_domain(period._base_domain())
                late = self.env['account.move.line'].search_count(late_domain) if late_domain else 0
            collected = sum(row['collected'] for row in balances.values())
            deductible = sum(row['deductible'] for row in balances.values())
            net = -sum(row['balance'] for row in balances.values())
            period.update({
                'collected_amount': collected, 'deductible_amount': deductible,
                'net_amount': net, 'late_count': late,
                'draft_count': self.env['account.move'].search_count(period._draft_domain())
                if period.state == 'open' else 0,
                'summary_html': period._summary_html(balances, net)})

    def _summary_html(self, balances, net):
        """Table of the tax accounts and the net amount (names escaped)."""
        currency = self.currency_id

        def amount(value):
            return '' if currency.is_zero(value) else format_amount(self.env, value, currency)
        closed = self.state == 'closed'
        head = Markup('<table class="table table-sm o_tax_period_summary"><thead><tr>'
                      '<th>%s</th>%s<th class="text-end">%s</th></tr></thead><tbody>') % (
            _("Account"),
            Markup('') if closed else Markup('<th class="text-end">%s</th><th class="text-end">%s</th>') % (
                _("Collected"), _("Deductible")),
            _("Cleared") if closed else _("To clear"))
        rows = Markup('')
        for account in sorted(balances, key=lambda a: a.code or ''):
            row = balances[account]
            if currency.is_zero(row['balance']) and currency.is_zero(row['collected']) \
                    and currency.is_zero(row['deductible']):
                continue
            rows += Markup('<tr><td>%s</td>%s<td class="text-end">%s</td></tr>') % (
                account.display_name,
                Markup('') if closed else Markup('<td class="text-end">%s</td><td class="text-end">%s</td>') % (
                    amount(row['collected']), amount(row['deductible'])),
                amount(-row['balance']))
        if not rows:
            return Markup('<p class="text-muted mb-0">%s</p>') % _("No tax items to clear in this period.")
        label = _("Net tax to pay") if net >= 0 else _("Net tax to get back")
        foot = Markup('<tr class="fw-bold"><td colspan="%s">%s</td><td class="text-end">%s</td></tr>') % (
            1 if closed else 3, label, format_amount(self.env, abs(net), currency))
        return head + rows + foot + Markup('</tbody></table>')

    def action_open_check(self):
        self.ensure_one()
        if self.env.context.get('check') == 'draft':
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                    'name': _("Draft entries with taxes"), 'domain': self._draft_domain(),
                    'views': [(False, 'list'), (False, 'form')]}
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move.line',
                'name': _("Tax items to clear"), 'domain': list(self._tax_item_domain()),
                'views': [(False, 'list'), (False, 'form')]}

    def action_open_tax_report(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.client', 'tag': 'kit_dynamic_report', 'name': _("Tax Report"),
            'params': {'model': 'account.dynamic.report.tax', 'options': {
                'company_id': self.company_id.id, 'date_preset': 'custom',
                'date_from': fields.Date.to_string(self.date_from),
                'date_to': fields.Date.to_string(self.date_to)}},
        }

    def action_open_move(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                'res_id': self.move_id.id, 'views': [(False, 'form')]}

    # ------------------------------------------------------------------
    # Periods
    # ------------------------------------------------------------------
    def action_create_next_period(self):
        """List button: the period after the last one of the company, with
        its settings; else the period ending before today (or starting the
        day after the Tax Return Lock Date)."""
        self._check_chief()
        company = self.env.company.root_id
        last = self.search([('company_id', '=', company.id)], order='date_to desc', limit=1)
        vals = {'company_id': company.id}
        if last:
            vals.update({
                'date_from': last.date_to + timedelta(days=1),
                'period_length': last.period_length,
                'journal_id': last.journal_id.id,
                'payable_account_id': last.payable_account_id.id,
                'receivable_account_id': last.receivable_account_id.id,
                'lock_tax_entries': last.lock_tax_entries})
        elif company.tax_lock_date:
            vals['date_from'] = company.tax_lock_date + timedelta(days=1)
        else:
            today = fields.Date.context_today(self)
            vals['date_from'] = date_utils.start_of(today - relativedelta(months=3), 'quarter')
        period = self.create(vals)
        return {'type': 'ir.actions.act_window', 'res_model': self._name,
                'res_id': period.id, 'views': [(False, 'form')], 'target': 'current'}

    # ------------------------------------------------------------------
    # Close / reopen
    # ------------------------------------------------------------------
    def _check_chief(self):
        if not (self.env.user.has_group('base_accounting_kit.group_account_chief')
                or self.env.su):
            raise UserError(_("Only Chief Accountants can start, close or "
                              "reopen tax periods."))

    def _net_label(self):
        return _("Net tax %s", self.name)

    def _closing_lines(self, balances):
        lines, label = [], _("Tax period %s", self.name)
        currency = self.currency_id
        for account, row in sorted(balances.items(), key=lambda item: item[0].code or ''):
            balance = currency.round(row['balance'])
            if currency.is_zero(balance):
                continue
            lines.append({'account_id': account.id, 'name': label,
                          'debit': -balance if balance < 0 else 0.0,
                          'credit': balance if balance > 0 else 0.0})
        net = currency.round(sum(currency.round(row['balance']) for row in balances.values()))
        if currency.compare_amounts(net, 0.0) < 0:
            if not self.payable_account_id:
                raise UserError(_("Set the Tax Payable Account: %s of tax is to pay.",
                                  format_amount(self.env, -net, currency)))
            lines.append({'account_id': self.payable_account_id.id, 'name': self._net_label(),
                          'debit': 0.0, 'credit': -net})
        elif currency.compare_amounts(net, 0.0) > 0:
            if not self.receivable_account_id:
                raise UserError(_("Set the Tax Receivable Account: %s of tax is to get back.",
                                  format_amount(self.env, net, currency)))
            lines.append({'account_id': self.receivable_account_id.id, 'name': self._net_label(),
                          'debit': net, 'credit': 0.0})
        return lines

    def action_close(self):
        self._check_chief()
        for period in self.filtered(lambda p: p.state == 'open'):
            if period.draft_count:
                raise UserError(_("Post or delete the draft entries with taxes up to "
                                  "the end of the period first (%s).", period.draft_count))
            earlier = self.search([('company_id', '=', period.company_id.id),
                                   ('state', '=', 'open'), ('date_to', '<', period.date_from)],
                                  limit=1)
            if earlier:
                raise UserError(_("Close %s first: tax periods are closed in order.",
                                  earlier.name))
            lines = period._closing_lines(period._account_balances())
            move = self.env['account.move']
            if lines:
                if not period.journal_id:
                    raise UserError(_("Choose the journal of the closing entry."))
                move = self.env['account.move'].create({
                    'move_type': 'entry', 'journal_id': period.journal_id.id,
                    'date': period.date_to, 'ref': _("Tax period %s", period.name),
                    'company_id': period.company_id.id,
                    'line_ids': [fields.Command.create(vals) for vals in lines]})
                move.action_post()
            company = period.company_id.sudo()
            # transaction time, as the create date of journal items
            vals = {'state': 'closed', 'move_id': move.id, 'closed_on': self.env.cr.now(),
                    'tax_lock_before': company.tax_lock_date}
            if period.lock_tax_entries and (not company.tax_lock_date
                                            or company.tax_lock_date < period.date_to):
                company.write({'tax_lock_date': period.date_to})
            period.write(vals)
            period.message_post(body=_("Tax period closed (%(entry)s); Tax Return Lock Date %(lock)s.",
                                       entry=move.name or _("nothing to clear"),
                                       lock=company.tax_lock_date or _("none")))
        return True

    def action_reopen(self):
        self._check_chief()
        for period in self.filtered(lambda p: p.state == 'closed'):
            later = self.search([('company_id', '=', period.company_id.id),
                                 ('state', '=', 'closed'), ('date_from', '>', period.date_to)],
                                limit=1)
            if later:
                raise UserError(_("Reopen %s first: only the last closed tax period "
                                  "can be reopened.", later.name))
            company = period.company_id.sudo()
            if company.hard_lock_date and company.hard_lock_date >= period.date_from:
                raise UserError(_("The Hard Lock Date (%s) covers this period. It is "
                                  "final, so the period cannot be reopened.",
                                  company.hard_lock_date))
            lock = company.tax_lock_date
            if lock and lock > period.date_to:
                raise UserError(_("The Tax Return Lock Date (%s) is after this period. "
                                  "Move it back in Lock Dates first.", lock))
            if lock == period.date_to and period.lock_tax_entries:
                company.write({'tax_lock_date': period.tax_lock_before})
            reversal = self.env['account.move']
            if period.move_id:
                date = period.move_id._get_accounting_date(period.date_to, False)
                reversal = period.move_id._reverse_moves([{
                    'date': date, 'ref': _("Reversal of %s", period.move_id.ref)}])
                reversal.action_post()
            period.write({'state': 'open', 'move_id': False, 'closed_on': False,
                          'tax_lock_before': False})
            period.message_post(body=_("Tax period reopened (%(entry)s); Tax Return Lock Date %(lock)s.",
                                       entry=reversal.name or _("no entry to reverse"),
                                       lock=company.tax_lock_date or _("none")))
        return True
