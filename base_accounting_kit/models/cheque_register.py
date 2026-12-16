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
"""Cheque register and PDC holding accounts.

A cheque is a payment with the PDC or Check method. Its status follows the
paper: incoming cheques are Received, then Deposited, then Cleared (or
Bounced, then Replaced or Cancelled); outgoing cheques are Issued, then
Cleared (or Stopped or Voided). A cheque turns Cleared by itself once a bank
statement line is matched with it.

Bouncing, stopping or voiding reverses the payment's journal entry, so the
invoices are open again; the reversal stays linked to the cheque. A bounced
cheque can carry the bank's charge, booked as an expense or recharged to the
customer.

Per bank journal, PDC payments are booked either on their effective date
(the kit's way so far) or at once on a holding account (post-dated cheques
receivable / payable) that the bank statement line clears.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import clean_context
from odoo.tools.safe_eval import safe_eval

CHEQUE_METHODS = ('pdc', 'check_printing')
CHEQUE_STATES = [
    ('received', "Received"),
    ('deposited', "Deposited"),
    ('issued', "Issued"),
    ('cleared', "Cleared"),
    ('bounced', "Bounced"),
    ('replaced', "Replaced"),
    ('cancelled', "Cancelled"),
    ('stopped', "Stopped"),
    ('void', "Voided"),
]
# states set by hand that the bank match must not overwrite
CLOSED_STATES = ('bounced', 'replaced', 'cancelled', 'stopped', 'void')
PDC_ACCOUNTING = [
    ('effective_date', "Entry on the effective date"),
    ('holding', "Holding account until cleared"),
]


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    pdc_accounting = fields.Selection(
        PDC_ACCOUNTING, string="PDC Accounting", required=True, default='effective_date',
        help="Entry on the effective date: a post-dated cheque is booked on the "
             "date it can be cashed.\nHolding account: it is booked at once on a "
             "post-dated cheques account and moves to the bank when the bank "
             "statement line is matched.")
    pdc_received_account_id = fields.Many2one(
        'account.account', string="Post-dated Cheques Receivable",
        domain="[('account_type', '=', 'asset_current'), ('reconcile', '=', True)]",
        check_company=True, help="Holds the customers' post-dated cheques until cleared.")
    pdc_issued_account_id = fields.Many2one(
        'account.account', string="Post-dated Cheques Payable",
        domain="[('account_type', '=', 'liability_current'), ('reconcile', '=', True)]",
        check_company=True, help="Holds the post-dated cheques given to vendors until cleared.")

    cheque_reminder_days = fields.Integer(
        string="Remind Before (days)", default=3,
        help="A to-do this many days before the cheque date of a cheque not cleared "
             "yet (deposit a received cheque, fund an issued one). 0: no reminder.")

    def _fill_bank_cash_dashboard_data(self, dashboard_data):
        """Cheques not cleared yet on the bank journal's card."""
        super()._fill_bank_cash_dashboard_data(dashboard_data)
        banks = self.filtered(lambda journal: journal.type == 'bank')
        if not banks:
            return
        groups = self.env['account.payment']._read_group(
            [('journal_id', 'in', banks.ids), ('is_cheque', '=', True),
             ('cheque_state', 'in', ('received', 'deposited', 'issued'))],
            ['journal_id', 'payment_type'], ['__count', 'amount_company_currency_signed:sum'])
        found = {(journal.id, kind): (count, total) for journal, kind, count, total in groups}
        for journal in banks:
            currency = journal.currency_id or journal.company_id.currency_id
            for kind, key in (('inbound', 'cheques_in_hand'), ('outbound', 'cheques_issued')):
                count, total = found.get((journal.id, kind), (0, 0.0))
                dashboard_data[journal.id].update({
                    key + '_count': count,
                    key + '_amount': currency.format(abs(total)),
                })

    def action_open_cheques(self):
        """Cheques in Hand or Cheques Issued of this journal (dashboard)."""
        self.ensure_one()
        xmlid = 'base_accounting_kit.action_cheques_issued' \
            if self.env.context.get('cheque_direction') == 'outbound' \
            else 'base_accounting_kit.action_cheques_in_hand'
        action = self.env['ir.actions.actions']._for_xml_id(xmlid)
        action['domain'] = list(safe_eval(action['domain'])) + [('journal_id', '=', self.id)]
        return action

    def write(self, vals):
        """Choosing holding accounts creates the missing accounts on save, so
        the journal can be switched in one step."""
        if vals.get('pdc_accounting') == 'holding':
            vals = dict(vals)
            vals.pop('pdc_accounting')
            res = super().write(vals) if vals else True
            self.action_create_pdc_accounts()
            return res
        return super().write(vals)

    @api.constrains('pdc_accounting', 'pdc_received_account_id', 'pdc_issued_account_id')
    def _check_pdc_accounts(self):
        for journal in self:
            if journal.pdc_accounting == 'holding' and not (
                    journal.pdc_received_account_id and journal.pdc_issued_account_id):
                raise UserError(_("Holding accounts need the post-dated cheques receivable "
                                  "and payable accounts (button Create Accounts)."))

    def _free_account_code(self, start):
        """First unused account code after ``start`` (digits only)."""
        self.ensure_one()
        digits = ''.join(char for char in (start or '') if char.isdigit()) or '100000'
        code, length = int(digits), len(digits)
        Account = self.env['account.account'].with_company(self.company_id)
        for _step in range(999):
            code += 1
            candidate = str(code).zfill(length)
            if not Account.search_count([('code', '=', candidate),
                                         *Account._check_company_domain(self.company_id)]):
                return candidate
        raise UserError(_("No free account code found after %s.", start))

    def action_create_pdc_accounts(self):
        """Create the two holding accounts next to the bank and the payable
        accounts of the chart, and switch the journal to holding accounts."""
        for journal in self:
            company = journal.company_id
            Account = self.env['account.account'].with_company(company)
            if not journal.pdc_received_account_id:
                journal.pdc_received_account_id = Account.create({
                    'name': _("Post-dated Cheques Receivable"),
                    'code': journal._free_account_code(journal.default_account_id.code),
                    'account_type': 'asset_current', 'reconcile': True,
                })
            if not journal.pdc_issued_account_id:
                payable = Account.search([*Account._check_company_domain(company),
                                          ('account_type', '=', 'liability_payable')],
                                         order='code', limit=1)
                journal.pdc_issued_account_id = Account.create({
                    'name': _("Post-dated Cheques Payable"),
                    'code': journal._free_account_code(payable.code if payable else '200000'),
                    'account_type': 'liability_current', 'reconcile': True,
                })
            # plain write: the override above would come back here
            super(AccountJournal, journal).write({'pdc_accounting': 'holding'})
        return True


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    is_cheque = fields.Boolean(string="Is a Cheque", compute='_compute_is_cheque', store=True)
    cheque_state = fields.Selection(
        CHEQUE_STATES, string="Cheque Status", compute='_compute_cheque_state',
        store=True, readonly=False, copy=False)
    cheque_deposit_date = fields.Date(string="Deposited On", copy=False)
    cheque_clearing_date = fields.Date(string="Cleared On", copy=False)
    cheque_return_date = fields.Date(string="Returned On", copy=False,
                                     help="Date the cheque bounced, was stopped or voided.")
    cheque_return_reason = fields.Char(string="Reason", copy=False)
    cheque_reversal_move_id = fields.Many2one('account.move', string="Reversal Entry",
                                              copy=False, readonly=True)
    cheque_charge_move_id = fields.Many2one('account.move', string="Bank Charge Entry",
                                            copy=False, readonly=True)
    replacement_payment_id = fields.Many2one('account.payment', string="Replaced By",
                                             copy=False, readonly=True)
    replaced_payment_id = fields.Many2one('account.payment', string="Replaces",
                                          copy=False, readonly=True)
    cheque_reminder_date = fields.Date(
        string="Reminded On", copy=False, readonly=True,
        help="Day the reminder before the cheque date was given.")
    spoiled_cheque_numbers = fields.Char(
        string="Spoiled Numbers", copy=False, readonly=True,
        help="Cheque numbers printed before for this payment and not used.")

    @api.depends('payment_method_line_id.code')
    def _compute_is_cheque(self):
        for payment in self:
            payment.is_cheque = payment.payment_method_line_id.code in CHEQUE_METHODS

    @api.depends('is_cheque', 'state', 'is_matched', 'payment_type')
    def _compute_cheque_state(self):
        for payment in self:
            current = payment.cheque_state
            if not payment.is_cheque or payment.state in ('draft', 'canceled'):
                payment.cheque_state = current if current in CLOSED_STATES else False
            elif current in CLOSED_STATES or current == 'cleared':
                payment.cheque_state = current
            elif payment.is_matched:
                payment.cheque_state = 'cleared'
            elif current == 'deposited':
                payment.cheque_state = current
            else:
                payment.cheque_state = 'received' if payment.payment_type == 'inbound' else 'issued'

    # --- PDC holding accounts ----------------------------------------
    def _uses_pdc_holding(self):
        self.ensure_one()
        return self.payment_method_line_id.code == 'pdc' \
            and self.journal_id.pdc_accounting == 'holding'

    @api.depends('payment_method_line_id', 'journal_id.pdc_accounting',
                 'journal_id.pdc_received_account_id', 'journal_id.pdc_issued_account_id')
    def _compute_outstanding_account_id(self):
        super()._compute_outstanding_account_id()
        for payment in self:
            if payment._uses_pdc_holding():
                payment.outstanding_account_id = (
                    payment.journal_id.pdc_received_account_id if payment.payment_type == 'inbound'
                    else payment.journal_id.pdc_issued_account_id)

    def _pdc_accounting_date(self):
        """With holding accounts the entry keeps the payment date."""
        self.ensure_one()
        if self._uses_pdc_holding():
            return self.date
        return super()._pdc_accounting_date()

    # --- lifecycle ------------------------------------------------------------
    def _check_cheque_state(self, allowed, action):
        for payment in self:
            if not payment.is_cheque or payment.cheque_state not in allowed:
                raise UserError(_("%(action)s is not possible for %(payment)s (status: %(state)s).",
                                  action=action, payment=payment.display_name,
                                  state=dict(CHEQUE_STATES).get(payment.cheque_state, _("none"))))

    def action_cheque_deposit(self):
        """The cheque is handed to the bank."""
        self._check_cheque_state(('received',), _("Deposit"))
        self.write({'cheque_state': 'deposited',
                    'cheque_deposit_date': fields.Date.context_today(self)})
        for payment in self:
            payment.message_post(body=_("Cheque deposited."))

    def action_cheque_clear(self):
        """The bank confirms the cheque; the entry still clears through the
        bank statement line."""
        self._check_cheque_state(('received', 'deposited', 'issued'), _("Clear"))
        self.write({'cheque_state': 'cleared',
                    'cheque_clearing_date': fields.Date.context_today(self)})
        for payment in self:
            payment.message_post(body=_("Cheque marked cleared."))

    def action_draft(self):
        """Reset to Draft starts the cheque's register trail again; a cheque
        closed with reversal or bank charge entries cannot go back."""
        for payment in self.filtered('is_cheque'):
            if payment.cheque_state in CLOSED_STATES and (
                    payment.cheque_reversal_move_id or payment.cheque_charge_move_id):
                entries = payment.cheque_reversal_move_id + payment.cheque_charge_move_id
                raise UserError(_(
                    "%(payment)s is %(state)s and has the entries %(entries)s; it cannot be "
                    "reset to draft.", payment=payment.display_name,
                    state=dict(CHEQUE_STATES)[payment.cheque_state],
                    entries=', '.join(entries.mapped('display_name'))))
        cheques = self.filtered(lambda p: p.is_cheque and p.state != 'draft')
        res = super().action_draft()
        cheques.write({'cheque_deposit_date': False, 'cheque_clearing_date': False,
                       'cheque_reminder_date': False})
        for payment in cheques:
            payment.message_post(body=_("Cheque reset to draft."))
        return res

    def _open_return_wizard(self, action):
        return {
            'type': 'ir.actions.act_window',
            'name': dict(self.env['cheque.return']._fields['action'].selection)[action],
            'res_model': 'cheque.return',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_ids': self.ids, 'default_action': action},
        }

    def action_cheque_bounce(self):
        self._check_cheque_state(('received', 'deposited', 'cleared'), _("Bounce"))
        if any(payment.payment_type != 'inbound' for payment in self):
            raise UserError(_("Only received cheques can bounce; stop or void an issued cheque."))
        return self._open_return_wizard('bounce')

    def action_cheque_stop(self):
        self._check_cheque_state(('issued',), _("Stop Payment"))
        return self._open_return_wizard('stop')

    def action_cheque_void(self):
        self._check_cheque_state(('issued',), _("Void"))
        return self._open_return_wizard('void')

    def _cheque_reverse(self, day, reason):
        """Reverse the payment's entry on ``day``: the invoices are open
        again; the cheque's open line on the bank side is closed by the
        reversal, a line already matched with the bank stays for the bank's
        return line."""
        self.ensure_one()
        self = self.with_context(clean_context(self.env.context))
        move = self.move_id
        if not move or move.state != 'posted':
            return self.env['account.move']
        liquidity, counterpart, _writeoff = self._seek_for_lines()
        open_liquidity = liquidity.filtered(lambda line: not line.reconciled)
        counterpart.filtered('reconciled').remove_move_reconcile()
        reversal = move._reverse_moves([{
            'date': day,
            'ref': _("Reversal of %(cheque)s: %(reason)s", cheque=self.display_name, reason=reason),
        }])
        reversal.action_post()
        for original in counterpart + open_liquidity:
            twin = reversal.line_ids.filtered(
                lambda line: line.account_id == original.account_id and not line.reconciled
                and line.partner_id == original.partner_id)[:1]
            if twin and twin.account_id.reconcile:
                (original + twin).reconcile()
        return reversal

    def _cheque_charge(self, day, amount, charge_account, recharge):
        """The bank's charge for a bounced cheque: paid from the bank side
        (matched later with the bank's line), booked as an expense or
        recharged to the customer."""
        self.ensure_one()
        self = self.with_context(clean_context(self.env.context))
        journal = self.env['account.journal'].search([
            *self.env['account.journal']._check_company_domain(self.company_id),
            ('type', '=', 'general')], limit=1)
        if not journal:
            raise UserError(_("A miscellaneous journal is needed for the bank charge."))
        # the journal's outstanding payments account, matched with the bank's line
        outbound = self.journal_id.outbound_payment_method_line_ids.filtered(
            lambda line: line.payment_account_id and line.code != 'pdc')[:1]
        bank_side = outbound.payment_account_id or self.journal_id.default_account_id
        debit_account = self.destination_account_id if recharge else charge_account
        label = _("Bank charge, bounced cheque %s", self.display_name)
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': day, 'ref': label,
            'line_ids': [
                fields.Command.create({'name': label, 'account_id': debit_account.id,
                                       'partner_id': self.partner_id.commercial_partner_id.id,
                                       'debit': amount}),
                fields.Command.create({'name': label, 'account_id': bank_side.id,
                                       'partner_id': self.partner_id.commercial_partner_id.id,
                                       'credit': amount}),
            ],
        })
        move.action_post()
        return move

    @api.model
    def _repair_cheque_entries(self):
        """Upgrade: a bounce, stop or void from the dialog could relink the
        payment to its reversal or bank charge entry; point it back to its
        own entry."""
        payments = self.search(['|', ('cheque_reversal_move_id', '!=', False),
                                ('cheque_charge_move_id', '!=', False)])
        for payment in payments:
            wrong = payment.cheque_reversal_move_id | payment.cheque_charge_move_id
            if payment.move_id not in wrong:
                continue
            own = self.env['account.move'].search([('origin_payment_id', '=', payment.id),
                                                   ('id', 'not in', wrong.ids)], limit=1)
            if own:
                payment.move_id = own

    def _cheque_controller_task(self, reason):
        """To-do for whoever chases the customer."""
        for payment in self:
            partner = payment.partner_id.commercial_partner_id
            user = partner.with_company(payment.company_id).collector_id or partner.user_id \
                or self.env.user
            payment.activity_schedule(
                'mail.mail_activity_data_todo', user_id=user.id,
                summary=_("Bounced cheque %s", payment.cheque_reference or payment.display_name),
                note=reason)

    def action_cheque_replace(self):
        """A new cheque for a bounced one: a draft payment for the same
        partner and amount, linked both ways."""
        self.ensure_one()
        self._check_cheque_state(('bounced',), _("Replace"))
        today = fields.Date.context_today(self)
        new = self.copy({
            'date': today,
            'effective_date': today,  # the new cheque's date, to adjust
            'memo': _("Replaces %s", self.display_name),
            'replaced_payment_id': self.id,
        })
        self.write({'cheque_state': 'replaced', 'replacement_payment_id': new.id})
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.payment',
            'view_mode': 'form', 'res_id': new.id,
        }

    def action_cheque_cancel(self):
        """Close a bounced cheque that will not be replaced."""
        self._check_cheque_state(('bounced',), _("Cancel"))
        self.write({'cheque_state': 'cancelled'})

    def action_cheque_reprint(self):
        """Print an issued cheque again on a new number; the old number is
        kept as spoiled."""
        self._check_cheque_state(('issued',), _("Reprint"))
        for payment in self:
            if payment.payment_method_line_id.code != 'check_printing' or not payment.check_number:
                raise UserError(_("Only printed cheques can be reprinted on a new number."))
            old = payment.check_number
            spoiled = ', '.join(filter(None, [payment.spoiled_cheque_numbers, old]))
            new_number = payment.journal_id.check_sequence_id.next_by_id() \
                if payment.journal_id.check_manual_sequencing else False
            payment.write({'spoiled_cheque_numbers': spoiled, 'is_sent': False,
                           'check_number': new_number})
            payment.message_post(body=_("Cheque number %s spoiled; printed again.", old))
        return self.print_checks()

    # --- reminders ---------------------------------------------------
    @api.model
    def _cron_cheque_reminders(self):
        """Daily: a to-do for each cheque not cleared whose cheque date is
        within the journal's reminder days; once per cheque."""
        today = fields.Date.context_today(self)
        cheques = self.search([
            ('is_cheque', '=', True), ('cheque_state', 'in', ('received', 'deposited', 'issued')),
            ('cheque_reminder_date', '=', False), ('journal_id.cheque_reminder_days', '>', 0),
        ])
        for payment in cheques:
            due = payment.effective_date or payment.date
            if (due - today).days > payment.journal_id.cheque_reminder_days:
                continue
            if payment.payment_type == 'inbound':
                summary = _("Deposit cheque %(number)s of %(partner)s (cheque date %(date)s)")
            else:
                summary = _("Fund cheque %(number)s to %(partner)s (cheque date %(date)s)")
            payment.activity_schedule(
                'mail.mail_activity_data_todo', date_deadline=max(due, today),
                user_id=(payment.create_uid if payment.create_uid.active and not payment.create_uid.share
                         else self.env.user).id,
                summary=summary % {'number': payment.cheque_reference or payment.check_number or payment.name,
                                   'partner': payment.partner_id.name or '',
                                   'date': fields.Date.to_string(due)})
            payment.cheque_reminder_date = today
