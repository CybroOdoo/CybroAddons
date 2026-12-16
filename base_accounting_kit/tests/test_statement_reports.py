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

from odoo import Command, fields
from odoo.tests import Form, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestStatementReports(AccountingKitTestCommon):
    """Follow-up Overview and the Customer / Vendor Balance
    Statement (layouts, ageing, bank accounts, exports, Email Statement)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({
            'name': 'Kit Statement Customer', 'is_company': True, 'email': 'cust@example.com'})
        cls.billing = cls.env['res.partner'].create({
            'name': 'Kit Statement Billing', 'parent_id': cls.customer.id, 'type': 'invoice',
            'email': 'billing@example.com'})
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit Statement Vendor', 'is_company': True})
        cls.period_start = cls.today - timedelta(days=60)
        plan = cls.env['account.followup']._default_plan(cls.company)
        cls.first_level = plan.followup_line_ids.sorted('delay')[:1]
        cls.env['res.partner.bank'].sudo().create({
            'partner_id': cls.company.partner_id.id, 'account_number': 'BE71096123456769',
            'allow_out_payment': True})

    def move(self, move_type, partner, amount, days_ago, due_days_ago=None):
        move = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id,
            'invoice_date': self.today - timedelta(days=days_ago),
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        if due_days_ago is not None:
            move.line_ids.filtered('date_maturity').date_maturity = self.today - timedelta(days=due_days_ago)
            move.invoice_date_due = self.today - timedelta(days=due_days_ago)
        return move

    def pay(self, move, amount, days_ago):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({
                'amount': amount, 'payment_date': self.today - timedelta(days=days_ago),
            }).action_create_payments()

    def statement(self, **options):
        values = {'date_preset': 'custom', 'date_from': fields.Date.to_string(self.period_start),
                  'date_to': fields.Date.to_string(self.today), 'partner_ids': self.customer.ids}
        values.update(options)
        return self.dyn('balance_statement').get_report(values)

    # ------------------------------------------------------------------
    # Follow-up Overview
    # ------------------------------------------------------------------
    def test_followup_overview(self):
        """A line per customer with its open documents in the age buckets,
        total, last level and credit controller; credit notes reduce it;
        options for disputed invoices, scope and credit controller; a click
        opens the customer's follow-up."""
        recent = self.move('out_invoice', self.customer, 100, 20, due_days_ago=10)
        old = self.move('out_invoice', self.customer, 400, 130, due_days_ago=100)
        refund = self.move('out_refund', self.customer, 30, 5)
        old.reminder_step_id = self.first_level
        self.customer.collector_id = self.env.user
        report = self.dyn('followup')
        result = report.get_report({'partner_ids': self.customer.ids, 'unfold_all': True})
        line = self.by_id(result)['partner_%s' % self.customer.id]
        not_due, days_30, days_60, days_90, over_90, total, level, collector = line['columns']
        self.assertAmount(days_30, 70)  # 100 invoice, -30 credit note of 5 days ago
        self.assertAmount(over_90, 400)
        self.assertAmount(not_due + days_30 + days_60 + days_90 + over_90, total)
        self.assertAmount(total, 470)
        self.assertEqual(level, self.first_level.name)
        self.assertEqual(collector, self.env.user.name)
        children = [l for l in result['lines'] if l.get('parent_id') == line['id']]
        self.assertEqual({c['id'] for c in children},
                         {'move_%s' % m.id for m in (recent, old, refund)})
        self.assertIn('credit note', self.by_id(result)['move_%s' % refund.id]['name'])
        old.in_dispute = True
        without = report.get_report({'partner_ids': self.customer.ids, 'include_disputed': False})
        self.assertAmount(self.by_id(without)['partner_%s' % self.customer.id]['columns'][5], 70)
        nobody = report.get_report({'partner_ids': self.customer.ids, 'collector_scope': 'none'})
        self.assertNotIn('partner_%s' % self.customer.id, self.by_id(nobody))
        action = report.action_open_line({}, 'partner_%s' % self.customer.id)
        self.assertEqual((action['res_model'], action['res_id']), ('res.partner', self.customer.id))
        self.assertEqual(report.action_open_line({}, 'move_%s' % old.id)['res_id'], old.id)

    def test_followup_overview_payments(self):
        """a payment not matched to an invoice is a row of its
        customer, in the age column of its date, and reduces the total; one
        dated after today is not counted; a click opens the payment entry."""
        self.move('out_invoice', self.customer, 1000, 50, due_days_ago=40)
        receivable = self.company_data['default_account_receivable']
        cash = self.kit_account('asset_cash')
        advance = self.kit_entry(self.today - timedelta(days=45),
                                 [(cash, 400, 0), (receivable, 0, 400, self.billing)])
        self.kit_entry(self.today + timedelta(days=7),
                       [(cash, 250, 0), (receivable, 0, 250, self.customer)])
        report = self.dyn('followup')
        result = report.get_report({'partner_ids': self.customer.ids, 'unfold_all': True})
        lines = self.by_id(result)
        not_due, days_30, days_60, days_90, over_90, total = lines['partner_%s' % self.customer.id]['columns'][:6]
        self.assertAmount(days_60, 600)  # 1000 due 40 days ago, -400 paid 45 days ago
        self.assertAmount(total, 600)
        self.assertAmount(lines['total']['columns'][5], 600)
        item = advance.line_ids.filtered(lambda l: l.account_id == receivable)
        row = lines['aml_%s' % item.id]
        self.assertIn('outstanding payment', row['name'])
        self.assertAmount(row['columns'][5], -400)
        self.assertEqual(report.action_open_line({}, 'aml_%s' % item.id)['res_id'], advance.id)
        self.assertFalse(report.action_open_line({}, 'aml_0'))

    # ------------------------------------------------------------------
    # Balance Statement
    # ------------------------------------------------------------------
    def test_balance_statement_activity(self):
        """Balance brought forward, invoices, credit notes and payments with
        a running balance, the balance at the end, ageing of what is open
        and the bank account to pay to; a contact selects its company."""
        before = self.move('out_invoice', self.customer, 500, 90, due_days_ago=60)
        invoice = self.move('out_invoice', self.billing, 300, 30, due_days_ago=0)
        self.move('out_refund', self.customer, 50, 10)
        self.pay(before, 200, 5)
        result = self.statement(partner_ids=self.billing.ids)
        lines = self.by_id(result)
        partner_line = lines['partner_%s' % self.customer.id]
        self.assertTrue(partner_line.get('unfolded'))
        self.assertAmount(partner_line['columns'][0], 300)
        self.assertAmount(partner_line['columns'][1], 250)
        self.assertAmount(partner_line['columns'][2], 550)
        self.assertAmount(lines['opening_%s' % self.customer.id]['columns'][2], 500)
        self.assertAmount(lines['closing_%s' % self.customer.id]['columns'][2], 550)
        invoice_line = lines['aml_%s' % invoice.line_ids.filtered('date_maturity').id]
        self.assertAmount(invoice_line['columns'][0], 300)
        self.assertAmount(invoice_line['columns'][2], 800)
        ageing = [lines['age_%s_%s' % (key, self.customer.id)]['columns'][2]
                  for key in ('not_due', 'days_1_30', 'days_31_60', 'days_61_90', 'days_over_90')]
        self.assertAmount(sum(ageing), 550)
        self.assertAmount(ageing[2], 300)  # 500 due 60 days ago, 200 paid
        bank = [l for l in result['lines'] if l['id'].startswith('bank_') and 'BE71' in l['name']]
        self.assertTrue(bank)
        plain = self.statement(show_ageing=False, show_bank=False)
        self.assertFalse([l for l in plain['lines'] if l['id'].startswith(('age_', 'bank_'))])

    def test_balance_statement_unpaid_and_vendor(self):
        """Unpaid only lists what is still open; a vendor statement shows
        the bills as amounts we owe (positive), without bank accounts."""
        paid = self.move('out_invoice', self.customer, 100, 20)
        self.pay(paid, 100, 10)
        open_invoice = self.move('out_invoice', self.customer, 250, 15, due_days_ago=5)
        result = self.statement(statement_layout='unpaid')
        lines = self.by_id(result)
        self.assertNotIn('aml_%s' % paid.line_ids.filtered('date_maturity').id, lines)
        row = lines['aml_%s' % open_invoice.line_ids.filtered('date_maturity').id]
        self.assertAmount(row['columns'][1], 250)
        self.assertEqual(row['columns'][2], '5')
        self.assertIn('due %s' % fields.Date.to_string(self.today - timedelta(days=5)), row['name'])
        self.assertAmount(lines['due_%s' % self.customer.id]['columns'][1], 250)
        # ageing in the Still to Pay column; one partner: no Total line
        self.assertAmount(lines['age_days_1_30_%s' % self.customer.id]['columns'][1], 250)
        self.assertNotIn('total', lines)
        # a period ending later: open amounts aged as of today
        later = self.by_id(self.statement(statement_layout='unpaid', date_to=fields.Date.to_string(
            self.today + timedelta(days=60))))
        self.assertEqual(later['aml_%s' % open_invoice.line_ids.filtered('date_maturity').id]['columns'][2], '5')
        self.assertAmount(later['age_days_1_30_%s' % self.customer.id]['columns'][1], 250)
        bill = self.move('in_invoice', self.vendor, 80, 10)
        vendor = self.statement(partner_ids=self.vendor.ids, partner_type='vendor')
        self.assertEqual(vendor['title'], 'Vendor Balance Statement')
        self.assertAmount(self.by_id(vendor)['partner_%s' % self.vendor.id]['columns'][2], 80)
        self.assertTrue(bill)
        self.assertFalse([l for l in vendor['lines'] if l['id'].startswith('bank_')])

    def test_statement_exports(self):
        """PDF and Excel carry the statement lines."""
        self.move('out_invoice', self.customer, 120, 10)
        options = {'date_preset': 'custom', 'date_from': fields.Date.to_string(self.period_start),
                   'date_to': fields.Date.to_string(self.today), 'partner_ids': self.customer.ids}
        html = self.pdf_html('balance_statement', options)
        self.assertIn('Kit Statement Customer', html)
        self.assertIn('Balance brought forward', html)
        sheet = self.xlsx_sheet('balance_statement', options)
        names = [row[0].value for row in sheet.iter_rows() if row and row[0].value]
        self.assertTrue(any('Balance brought forward' in str(name) for name in names))
        self.assertTrue(self.dyn('followup').action_export_pdf({})['data'])

    def test_email_statement(self):
        """Email Statement: the composer gets the template's subject and
        body, the invoice address and the statement PDF; sending logs the
        email with the file in the customer's chatter."""
        self.move('out_invoice', self.customer, 120, 10)
        action = self.customer.with_context(statement_type='customer').action_email_statement()
        mailing = Form(self.env['balance.statement.mailing'].with_context(action['context'])).save()
        composer_action = mailing.action_open_composer()
        ctx = composer_action['context']
        self.assertEqual(ctx['default_partner_ids'], self.billing.ids)
        self.assertIn(self.company.name, ctx['default_subject'])
        body = str(ctx['default_body'])
        for text in ('Statement period', 'Balance at', 'Of which overdue', '120.00', 'Please pay to',
                     'BE71 0961 2345 6769'):
            self.assertIn(text, body)
        attachment = self.env['ir.attachment'].browse(ctx['default_attachment_ids'])
        self.assertTrue(attachment.raw)
        self.assertTrue(attachment.name.endswith('.pdf'))
        composer = self.env['mail.compose.message'].with_context(ctx).create({})
        composer.action_send_mail()
        message = self.customer.message_ids.filtered(lambda m: m.attachment_ids == attachment)
        self.assertEqual(message.partner_ids, self.billing)
        self.assertEqual(attachment.res_model, 'res.partner')

    def test_contact_buttons(self):
        """Open Statement opens the Balance Statement of the contact's
        company, customer or vendor."""
        action = self.billing.with_context(statement_type='vendor').action_open_balance_statement()
        self.assertEqual(action['tag'], 'kit_dynamic_report')
        self.assertEqual(action['params']['options'], {'partner_ids': self.customer.ids,
                                                      'partner_type': 'vendor'})

    def test_statement_template_refresh(self):
        """Upgrade: the first, unedited template body gets the summary; an
        edited body is left alone."""
        template = self.env.ref('base_accounting_kit.mail_template_balance_statement')
        template.body_html = '<p>Hello</p><p>Please find attached the statement of your account with us.</p>'
        self.assertTrue(self.env['res.partner']._refresh_statement_template())
        self.assertIn('statement_summary', str(template.body_html))
        template.body_html = '<p>Our own text</p>'
        self.assertFalse(self.env['res.partner']._refresh_statement_template())
        self.assertEqual(str(template.body_html), '<p>Our own text</p>')
