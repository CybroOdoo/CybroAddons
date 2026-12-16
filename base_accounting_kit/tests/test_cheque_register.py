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
from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestChequeRegister(AccountingKitTestCommon):
    """Cheque status, deposit, clear (by hand and by the bank
    match), bounce with bank charge, stop, void, reprint, replace, and PDC
    holding accounts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.company_data['default_journal_bank']
        cls.receipts = cls.kit_account('asset_current')
        cls.pdc_in = cls.bank.inbound_payment_method_line_ids.filtered(lambda l: l.code == 'pdc')[:1]
        cls.pdc_out = cls.bank.outbound_payment_method_line_ids.filtered(lambda l: l.code == 'pdc')[:1]
        for line, kind in ((cls.pdc_in, 'inbound'), (cls.pdc_out, 'outbound')):
            if not line:
                line = cls.env['account.payment.method.line'].create({
                    'journal_id': cls.bank.id,
                    'payment_method_id': cls.env['account.payment.method'].search(
                        [('code', '=', 'pdc'), ('payment_type', '=', kind)], limit=1).id})
            line.payment_account_id = cls.env['account.account'].create({
                'name': 'Kit outstanding %s' % kind, 'code': 'KITOUT%s' % kind[:2].upper(),
                'account_type': 'asset_current', 'reconcile': True})
        cls.pdc_in = cls.bank.inbound_payment_method_line_ids.filtered(lambda l: l.code == 'pdc')[:1]
        cls.pdc_out = cls.bank.outbound_payment_method_line_ids.filtered(lambda l: l.code == 'pdc')[:1]
        cls.charges = cls.kit_account('expense')

    def cheque(self, invoice=None, kind='inbound', days=10, amount=1000.0, method=None):
        """A posted cheque payment, matched with ``invoice`` when given."""
        payment = self.env['account.payment'].create({
            'payment_type': kind,
            'partner_type': 'customer' if kind == 'inbound' else 'supplier',
            'partner_id': self.partner_a.id, 'amount': amount, 'journal_id': self.bank.id,
            'date': self.today, 'effective_date': self.today + timedelta(days=days),
            'payment_method_line_id': (method or (self.pdc_in if kind == 'inbound' else self.pdc_out)).id,
            'cheque_reference': 'CHQ-%s' % amount,
        })
        payment.action_post()
        if invoice:
            lines = (payment.move_id.line_ids + invoice.line_ids).filtered(
                lambda l: l.account_id == invoice.line_ids.filtered(
                    lambda x: x.display_type == 'payment_term').account_id and not l.reconciled)
            lines.reconcile()
        return payment

    def invoice(self, amount=1000.0):
        return self.init_invoice('out_invoice', partner=self.partner_a, amounts=[amount],
                                 invoice_date=self.today, post=True, taxes=[])

    def bounce(self, payments, **values):
        """Confirm the dialog as the button opens it (same context); the
        payments keep their own entry and number."""
        before = {payment: (payment.move_id, payment.name) for payment in payments}
        action = payments[:1]._open_return_wizard(values.pop('action', 'bounce'))
        wizard = self.env['cheque.return'].with_context(action['context'], default_payment_ids=payments.ids).create(
            dict({'reason': 'Insufficient funds'}, **values))
        wizard.action_confirm()
        for payment, (move, name) in before.items():
            self.assertEqual((payment.move_id, payment.name), (move, name))

    def test_received_deposit_clear(self):
        """A customer PDC is Received when posted, then Deposited and Cleared;
        with the default accounting its entry is dated on the cheque date."""
        payment = self.cheque()
        self.assertTrue(payment.is_cheque)
        self.assertEqual(payment.cheque_state, 'received')
        self.assertEqual(payment.move_id.date, payment.effective_date)
        payment.action_cheque_deposit()
        self.assertEqual((payment.cheque_state, payment.cheque_deposit_date), ('deposited', self.today))
        with self.assertRaises(UserError):
            payment.action_cheque_deposit()
        payment.action_cheque_clear()
        self.assertEqual(payment.cheque_state, 'cleared')

    def test_reset_to_draft(self):
        """Reset to Draft clears the deposit / clearing / reminder dates and
        the status starts again on confirm; a bounced cheque with its
        reversal entry cannot be reset."""
        payment = self.cheque()
        payment.action_cheque_deposit()
        payment.action_cheque_clear()
        payment.cheque_reminder_date = self.today
        payment.action_draft()
        self.assertRecordValues(payment, [{
            'state': 'draft', 'cheque_state': False, 'cheque_deposit_date': False,
            'cheque_clearing_date': False, 'cheque_reminder_date': False}])
        self.assertIn('reset to draft', payment.message_ids[0].body)
        payment.action_post()
        self.assertEqual(payment.cheque_state, 'received')
        bounced = self.cheque(amount=250.0)
        self.bounce(bounced)
        with self.assertRaises(UserError):
            bounced.action_draft()
        self.assertEqual(bounced.cheque_state, 'bounced')

    def test_cleared_by_bank_match(self):
        """Matching the cheque's line with the bank turns it Cleared."""
        payment = self.cheque(days=0)
        liquidity, _counterpart, _writeoff = payment._seek_for_lines()
        bank_entry = self.kit_entry(self.today, [
            (self.bank.default_account_id, 1000.0, 0.0),
            (liquidity.account_id, 0.0, 1000.0, self.partner_a)])
        (liquidity + bank_entry.line_ids.filtered(lambda l: l.account_id == liquidity.account_id)).reconcile()
        payment.invalidate_recordset()
        self.assertTrue(payment.is_matched)
        self.assertEqual(payment.cheque_state, 'cleared')
        # bounced after clearing: the reversal's bank-side line stays open
        # for the bank's return line; the original keeps its bank match
        self.bounce(payment, create_task=False)
        reversal_line = payment.cheque_reversal_move_id.line_ids.filtered(
            lambda l: l.account_id == liquidity.account_id)
        self.assertFalse(reversal_line.reconciled)
        self.assertTrue(liquidity.reconciled)
        self.assertEqual(payment.cheque_state, 'bounced')

    def test_bounce_with_charge(self):
        """A bounced cheque reverses the payment entry (the invoice is open
        again), books the bank charge on the customer and leaves a task."""
        invoice = self.invoice()
        payment = self.cheque(invoice, days=0)
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        payment.action_cheque_deposit()
        self.bounce(payment, charge_amount=25.0, recharge=True)
        self.assertEqual(payment.cheque_state, 'bounced')
        self.assertEqual(payment.cheque_return_reason, 'Insufficient funds')
        self.assertEqual(payment.cheque_reversal_move_id.state, 'posted')
        self.assertEqual(invoice.payment_state, 'not_paid')
        charge = payment.cheque_charge_move_id
        receivable = charge.line_ids.filtered(lambda l: l.account_id == payment.destination_account_id)
        self.assertEqual(receivable.debit, 25.0)
        self.assertEqual(payment.activity_ids[:1].summary, 'Bounced cheque CHQ-1000.0')
        with self.assertRaises(UserError):
            self.bounce(payment)
        # bank charge as an expense needs its account
        other = self.cheque(self.invoice(500.0), days=0, amount=500.0)
        with self.assertRaises(UserError):
            self.bounce(other, charge_amount=10.0)
        self.bounce(other, charge_amount=10.0, charge_account_id=self.charges.id, create_task=False)
        self.assertEqual(other.cheque_charge_move_id.line_ids.filtered(
            lambda l: l.account_id == self.charges).debit, 10.0)

    def test_replace_and_close(self):
        """A bounced cheque is replaced by a new draft payment linked both
        ways, or closed without replacement."""
        payment = self.cheque()
        self.bounce(payment, create_task=False)
        action = payment.action_cheque_replace()
        new = self.env['account.payment'].browse(action['res_id'])
        self.assertEqual((payment.cheque_state, payment.replacement_payment_id), ('replaced', new))
        self.assertEqual((new.state, new.replaced_payment_id, new.amount), ('draft', payment, 1000.0))
        other = self.cheque(amount=300.0)
        self.bounce(other, create_task=False)
        other.action_cheque_cancel()
        self.assertEqual(other.cheque_state, 'cancelled')

    def test_issued_stop_void(self):
        """A vendor cheque is Issued; Stop Payment and Void reverse its entry."""
        bill = self.init_invoice('in_invoice', partner=self.partner_a, amounts=[400.0],
                                 invoice_date=self.today, post=True, taxes=[])
        payment = self.cheque(bill, kind='outbound', days=0, amount=400.0)
        self.assertEqual(payment.cheque_state, 'issued')
        with self.assertRaises(UserError):
            payment.action_cheque_bounce()
        self.bounce(payment, action='stop', reason='Lost in the post')
        self.assertEqual(payment.cheque_state, 'stopped')
        self.assertEqual(bill.payment_state, 'not_paid')
        other = self.cheque(kind='outbound', amount=150.0)
        self.bounce(other, action='void', reason='Written wrong')
        self.assertEqual(other.cheque_state, 'void')
        self.assertTrue(other.cheque_reversal_move_id)

    def test_reprint_on_new_number(self):
        """Reprinting an issued cheque keeps the old number as spoiled and
        takes the next number of the journal."""
        check = self.bank.outbound_payment_method_line_ids.filtered(lambda l: l.code == 'check_printing')[:1]
        if not check:
            check = self.env['account.payment.method.line'].create({
                'journal_id': self.bank.id,
                'payment_method_id': self.env.ref('account_check_printing.account_payment_method_check').id})
        self.bank.check_manual_sequencing = True
        self.bank.cheque_design_id = self.env.ref('base_accounting_kit.cheque_design_us_letter')
        payment = self.cheque(kind='outbound', amount=200.0, method=check)
        payment.is_sent = True
        first = payment.check_number
        self.assertEqual(payment.cheque_state, 'issued')
        payment.action_cheque_reprint()
        self.assertEqual(payment.spoiled_cheque_numbers, first)
        self.assertNotEqual(payment.check_number, first)
        self.assertTrue(payment.is_sent)

    def test_switch_to_holding_on_save(self):
        """Choosing holding accounts on the journal and saving creates the
        two accounts (the form no longer blocks on empty accounts)."""
        from odoo.tests import Form
        with Form(self.bank) as journal:
            journal.pdc_accounting = 'holding'
        self.assertEqual(self.bank.pdc_accounting, 'holding')
        self.assertTrue(self.bank.pdc_received_account_id and self.bank.pdc_issued_account_id)

    def test_holding_accounts(self):
        """With holding accounts a PDC is booked at once on the post-dated
        cheques account, dated on the payment date."""
        self.bank.action_create_pdc_accounts()
        self.assertEqual(self.bank.pdc_accounting, 'holding')
        holding_in, holding_out = self.bank.pdc_received_account_id, self.bank.pdc_issued_account_id
        self.assertEqual((holding_in.account_type, holding_out.account_type),
                         ('asset_current', 'liability_current'))
        payment = self.cheque(days=30)
        self.assertEqual(payment.outstanding_account_id, holding_in)
        self.assertEqual(payment.move_id.date, self.today)
        self.assertTrue(payment.move_id.line_ids.filtered(lambda l: l.account_id == holding_in))
        issued = self.cheque(kind='outbound', days=30, amount=80.0)
        self.assertEqual(issued.outstanding_account_id, holding_out)
        with self.assertRaises(UserError):
            self.bank.pdc_issued_account_id = False

    def test_maturity_report(self):
        """PDC Maturity: received and issued cheques not cleared, by cheque
        date (overdue, next 7 days, next 30 days, later); unfolds to the
        cheques, which open their payment; PDF and Excel follow."""
        overdue = self.cheque(days=-3, amount=100.0)
        soon = self.cheque(days=5, amount=200.0)
        later = self.cheque(days=60, amount=300.0)
        issued = self.cheque(kind='outbound', days=20, amount=50.0)
        cleared = self.cheque(days=2, amount=999.0)
        cleared.action_cheque_clear()
        report = self.dyn('cheque_maturity')
        lines = self.by_id(report.get_report({'journal_ids': self.bank.ids}))
        received = lines['cheques_inbound']['columns']
        self.assertAmount(received[0], 100.0)
        self.assertAmount(received[1], 200.0)
        self.assertAmount(received[3], 300.0)
        self.assertAmount(received[4], 600.0)
        self.assertAmount(lines['cheques_outbound']['columns'][2], 50.0)
        children = report.get_lines({'journal_ids': self.bank.ids}, 'cheques_inbound')
        self.assertEqual([c['id'] for c in children],
                         ['payment_%s' % p.id for p in (overdue, soon, later)])
        self.assertIn('3 days past', children[0]['name'])
        self.assertEqual(children[1]['columns'][-1], 'Received')
        action = report.action_open_line({}, 'payment_%s' % soon.id)
        self.assertEqual((action['res_model'], action['res_id']), ('account.payment', soon.id))
        only_issued = self.by_id(report.get_report({'journal_ids': self.bank.ids,
                                                    'cheque_direction': 'outbound'}))
        self.assertNotIn('cheques_inbound', only_issued)
        self.assertIn('Cheques Received', self.pdf_html('cheque_maturity', {'journal_ids': self.bank.ids}))
        self.assertIn('Next 7 Days', self.sheet_values(self.xlsx_sheet('cheque_maturity', {})))
        self.assertTrue(issued)

    def test_reminders_and_dashboard(self):
        """A to-do a set number of days before the cheque date, once; the
        bank journal's card counts the cheques not cleared."""
        self.bank.cheque_reminder_days = 3
        near = self.cheque(days=2, amount=120.0)
        far = self.cheque(days=20, amount=80.0)
        issued = self.cheque(kind='outbound', days=1, amount=40.0)
        Payment = self.env['account.payment']
        Payment._cron_cheque_reminders()
        self.assertEqual(near.cheque_reminder_date, self.today)
        self.assertIn('Deposit cheque', near.activity_ids.summary)
        self.assertIn('Fund cheque', issued.activity_ids.summary)
        self.assertFalse(far.activity_ids)
        Payment._cron_cheque_reminders()
        self.assertEqual(len(near.activity_ids), 1)
        data = self.bank._get_journal_dashboard_data_batched()[self.bank.id]
        self.assertEqual((data['cheques_in_hand_count'], data['cheques_issued_count']), (2, 1))
        self.assertIn('200.00', data['cheques_in_hand_amount'])
        action = self.bank.with_context(cheque_direction='outbound').action_open_cheques()
        self.assertEqual(Payment.search(action['domain']), issued)
