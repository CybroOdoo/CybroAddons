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
from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestChequeDesign(AccountingKitTestCommon):
    """cheque designs (sheet, items in mm, paper format), the
    preview and sample print, and Print Checks with a design."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.design = cls.env['cheque.design'].create({
            'name': 'Kit test cheque', 'sheet_width': 210, 'sheet_height': 297, 'cheque_height': 99,
            'cheques_per_page': 3, 'date_style': '%d/%m/%Y',
            'item_ids': [
                Command.create({'kind': 'date', 'x': 155, 'y': 10, 'width': 45}),
                Command.create({'kind': 'payee', 'x': 22, 'y': 30, 'width': 130}),
                Command.create({'kind': 'amount', 'x': 155, 'y': 44, 'width': 45, 'align': 'right'}),
                Command.create({'kind': 'amount_words', 'x': 22, 'y': 40, 'width': 130, 'lines': 2}),
                Command.create({'kind': 'crossing', 'x': 5, 'y': 5, 'width': 30, 'rotation': -20,
                                'text': 'Account Payee Only'}),
                Command.create({'kind': 'documents', 'x': 22, 'y': 70, 'width': 120}),
            ]})
        cls.journal = cls.company_data['default_journal_bank']
        cls.method_line = cls.journal.outbound_payment_method_line_ids.filtered(
            lambda l: l.code == 'check_printing')[:1]
        if not cls.method_line:
            cls.method_line = cls.env['account.payment.method.line'].create({
                'journal_id': cls.journal.id,
                'payment_method_id': cls.env.ref('account_check_printing.account_payment_method_check').id})
        cls.journal.check_manual_sequencing = True
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit Cheque Vendor'})

    def payment(self, amount=1234.56):
        payment = self.env['account.payment'].create({
            'payment_type': 'outbound', 'partner_type': 'supplier', 'partner_id': self.vendor.id,
            'amount': amount, 'journal_id': self.journal.id, 'date': date(2026, 12, 31),
            'payment_method_line_id': self.method_line.id, 'memo': 'Kit cheque memo'})
        payment.action_post()
        return payment

    def test_paper_format(self):
        """Each design has its own sheet without margins; it follows the
        design and goes with it; sizes are checked."""
        paper = self.design.paperformat_id
        self.assertEqual((paper.format, paper.page_width, paper.page_height), ('custom', 210, 297))
        self.assertEqual((paper.margin_top, paper.margin_left), (0, 0))
        self.design.sheet_width = 216
        self.assertEqual(paper.page_width, 216)
        report = self.env.ref('base_accounting_kit.action_report_cheque_design')
        self.assertEqual(report.with_context(cheque_design_id=self.design.id).get_paperformat(), paper)
        with self.assertRaises(ValidationError):
            self.design.cheques_per_page = 4
        with self.assertRaises(ValidationError):
            self.design.cheque_height = 100
        copy = self.design.copy()
        self.assertNotEqual(copy.paperformat_id, paper)
        self.assertEqual(len(copy.item_ids), 6)
        copy_paper = copy.paperformat_id
        copy.unlink()
        self.assertFalse(copy_paper.exists())

    def test_cheque_values_and_layout(self):
        """A payment prints its date, payee, amount with filler, amount in
        words and paid documents, each at its place in mm; boxed dates."""
        payment = self.payment()
        values = self.design._cheque_values(payment)
        self.assertEqual(values['date'], '31/12/2026')
        self.assertEqual(values['payee'], 'Kit Cheque Vendor')
        self.assertEqual(values['amount'], '*1,234.56*')
        self.assertTrue(values['amount_words'])
        html = str(self.design._render_sheets([values, values]))
        self.assertIn('left: 155.0mm', html)
        self.assertIn('top: 129.0mm', html)  # second cheque: 99 + 30
        self.assertIn('rotate(-20.0deg)', html)
        self.assertIn('Account Payee Only', html)
        self.assertIn('Kit Cheque Vendor', html)
        self.design.write({'date_style': 'boxes', 'currency_symbol': True, 'shift_x': 2, 'shift_y': -1})
        values = self.design._cheque_values(payment)
        self.assertEqual(values['date'], '31122026')
        self.assertIn('$', values['amount'])
        html = str(self.design._render_sheets([values]))
        self.assertEqual(html.count('width: 5.0mm; text-align: center;'), 8)
        self.assertIn('left: 157.0mm', html)
        self.assertIn('top: 9.0mm', html)

    def test_preview_and_sample(self):
        """The form shows the sample cheque; Print Sample prints a sheet of
        sample cheques with outlines."""
        form = Form(self.design)
        self.assertIn('Sample Supplies Ltd', str(form.design_preview))
        with form.item_ids.new() as item:
            item.kind = 'text'
            item.text = 'Kit preview text'
        self.assertIn('Kit preview text', str(form.design_preview))
        action = self.design.action_print_sample()
        self.assertEqual(action['report_name'], 'base_accounting_kit.report_cheque_design')
        report = self.env.ref('base_accounting_kit.action_report_cheque_design')
        html = report.with_context(cheque_design_id=self.design.id)._render_qweb_html(
            report.report_name, [], data=action['data'])[0].decode()
        self.assertEqual(html.count('Sample Supplies Ltd'), 3)
        self.assertIn('dashed', html)

    def test_print_checks_with_design(self):
        """Print Checks on a journal with a design prints the cheque with it
        and marks the payment sent; core numbering is kept."""
        self.journal.cheque_design_id = self.design
        payment = self.payment(500)
        payment.check_number = '000777'
        action = payment.print_checks()
        self.assertEqual(action['report_name'], 'base_accounting_kit.report_cheque_design')
        self.assertEqual(action['context']['cheque_design_id'], self.design.id)
        self.assertTrue(payment.is_sent)
        report = self.env.ref('base_accounting_kit.action_report_cheque_design')
        # as the web client asks for it: no ids in the URL, only the data
        html = report.with_context(cheque_design_id=self.design.id)._render_qweb_html(
            report.report_name, None, data=dict(action['data']))[0].decode()
        self.assertIn('Kit Cheque Vendor', html)
        self.assertIn('500.00', html)
        self.assertNotIn('dashed', html)

    def test_company_default_design(self):
        """A bank journal without a design prints with the company's
        Default Cheque Design; the journal's own design wins; Print Check
        shows on the payment once a design is reachable."""
        self.journal.cheque_design_id = False
        self.env.company.cheque_design_id = False
        payment = self.payment(300)
        if len(self.env['res.company']._fields['account_check_printing_layout'].selection) == 1:
            self.assertFalse(payment.check_layout_available)
        self.env.company.cheque_design_id = self.design
        payment.invalidate_recordset(['check_layout_available'])
        self.assertTrue(payment.check_layout_available)
        self.assertEqual(self.journal._print_cheque_design(), self.design)
        action = payment.print_checks()
        self.assertEqual(action['context']['cheque_design_id'], self.design.id)
        starter = self.env.ref('base_accounting_kit.cheque_design_generic_a4')
        self.journal.cheque_design_id = starter
        self.assertEqual(self.journal._print_cheque_design(), starter)
        settings = self.env['res.config.settings'].create({})
        self.assertEqual(settings.cheque_design_id, self.design)

    def test_starter_design(self):
        """A starter design ships with the module."""
        starter = self.env.ref('base_accounting_kit.cheque_design_generic_a4')
        self.assertEqual(len(starter.item_ids), 11)
        self.assertTrue(starter.paperformat_id)
        stub = starter.item_ids.filtered(lambda item: item.y >= 99)
        self.assertEqual(set(stub.mapped('kind')), {'number', 'payee', 'documents', 'date', 'amount'})
        # the upgrade leaves a completed starter alone
        self.env['cheque.design']._complete_starter_stub()
        self.assertEqual(len(starter.item_ids), 11)

    def test_stub_and_words(self):
        """Amount in words starts with a capital; the stub dates follow the
        design's date style and the paid documents get a total line; the
        filler runs after the last line of words only."""
        values = self.design._sample_values()
        self.assertTrue(values['amount_words'][0].isupper())
        self.assertEqual(values['documents']['rows'][0][0], '03/11/2026')
        self.assertIn('1,234.56', values['documents']['total'])
        html = str(self.design._render_sheets([values]))
        self.assertIn('Total', html)
        self.assertIn('display: inline-block; width: 0; white-space: nowrap;', html)
        self.design.date_style = 'boxes'
        self.assertEqual(self.design._sample_values()['documents']['rows'][0][0], '03/11/2026')
        self.design.date_style = '%m/%d/%Y'
        self.assertEqual(self.design._sample_values()['documents']['rows'][1][0], '11/18/2026')

    def test_regional_starters(self):
        """regional starter designs ship with their sheet, a paper
        format of that size and every item inside the sheet; each renders
        the sample cheque; numeric boxed dates in Y-M-D and M-D-Y order."""
        sizes = {
            'cheque_design_us_letter': (215.9, 279.4, 1),
            'cheque_design_ca_letter': (215.9, 279.4, 1),
            'cheque_design_uk_a4': (210, 297, 1),
            'cheque_design_gulf_single': (180, 85, 1),
            'cheque_design_in_cts': (202, 92, 1),
            'cheque_design_a4_three': (210, 297, 3),
        }
        for xmlid, (width, height, per_page) in sizes.items():
            design = self.env.ref('base_accounting_kit.' + xmlid)
            self.assertEqual((design.sheet_width, design.sheet_height, design.cheques_per_page),
                             (width, height, per_page), xmlid)
            self.assertEqual((design.paperformat_id.page_width, design.paperformat_id.page_height),
                             (round(width), round(height)), xmlid)
            for item in design.item_ids:
                self.assertLessEqual(item.x + item.width, width + 0.01, '%s %s' % (xmlid, item.kind))
                self.assertLess(item.y, height, '%s %s' % (xmlid, item.kind))
            html = str(design._render_sheets([design._sample_values()] * per_page))
            self.assertEqual(html.count('Sample Supplies Ltd'),
                             per_page * len(design.item_ids.filtered(lambda i: i.kind == 'payee')), xmlid)
        us = self.env.ref('base_accounting_kit.cheque_design_us_letter')
        self.assertEqual(len(us.item_ids.filtered(lambda i: i.kind == 'documents')), 2)
        canada = self.env.ref('base_accounting_kit.cheque_design_ca_letter')
        self.assertEqual(canada._date_text(date(2026, 12, 31)), '20261231')
        self.assertEqual(canada._stub_date_text(date(2026, 12, 31)), '2026-12-31')
        html = str(canada._render_sheets([canada._sample_values()]))
        self.assertEqual(html.count('width: 4.5mm; text-align: center;'), 8)  # stubs: written out
        self.assertIn(canada._sample_values()['stub_date'], html)
        canada.date_style = 'boxes_mdy'
        self.assertEqual(canada._date_text(date(2026, 12, 31)), '12312026')

    def test_wording_standards(self):
        """US / Canadian wording keeps "and" for the cents only; Indian
        English gives lakh / crore in figures and words; currencies that core
        words in Title Case come out in sentence case."""
        usd = self.env.ref('base.USD')
        us = self.env.ref('base_accounting_kit.cheque_design_us_letter')
        self.assertEqual(us._cheque_wording(1234567.89, usd),
                         'One million two hundred thirty-four thousand five hundred sixty-seven '
                         'dollars and 89/100')
        self.env['res.lang']._activate_lang('en_IN')
        inr = self.env.ref('base.INR')
        inr.active = True
        india = self.env.ref('base_accounting_kit.cheque_design_in_cts')
        india.wording_lang = 'en_IN'
        self.assertEqual(india._amount_text(1234567.89, inr), '*12,34,567.89*')
        self.assertTrue(india._cheque_wording(1234567.89, inr, 'en_IN', 'Only').startswith('Twelve lakh'))
        aed = self.env.ref('base.AED')
        aed.active = True
        gulf = self.env.ref('base_accounting_kit.cheque_design_gulf_single')
        words = gulf._cheque_wording(1234.5, aed, ending='Only')
        self.assertTrue(words.startswith('One thousand, two hundred and thirty-four'), words)
        self.assertTrue(words.endswith(' Only'))

    def test_amount_in_words(self):
        """cents as a fraction (US / Canada), an ending such as Only,
        the currency's unit names (rupees / paise), and a second language
        written right to left (Arabic)."""
        usd = self.env.ref('base.USD')
        us = self.env.ref('base_accounting_kit.cheque_design_us_letter')
        words = us._cheque_wording(1234.56, usd)
        self.assertIn('and 56/100', words)
        self.assertNotIn('cent', words.lower())
        self.assertTrue(words[0].isupper())
        self.assertIn('and 00/100', us._cheque_wording(1234.0, usd))  # usual on US cheques
        india = self.env.ref('base_accounting_kit.cheque_design_in_cts')
        words = india._cheque_wording(1500.25, self.env.ref('base.INR'), ending=india.words_ending)
        self.assertTrue(words.endswith(' Only'))
        self.assertIn('rupee', words.lower())
        self.assertIn('paise', words.lower())
        self.env['res.lang']._activate_lang('ar_001')
        gulf = self.env.ref('base_accounting_kit.cheque_design_gulf_single')
        gulf.extra_wording_lang = 'ar_001'
        values = gulf._sample_values()
        self.assertTrue(values['amount_words'].endswith(' Only'))
        self.assertTrue(any('؀' <= char <= 'ۿ' for char in values['amount_words_extra']))
        self.assertEqual(values['wording_direction'], 'rtl')
        html = str(gulf._render_sheets([values]))
        self.assertIn('dir="rtl"', html)
        self.assertIn(values['amount_words_extra'][:5], html)
