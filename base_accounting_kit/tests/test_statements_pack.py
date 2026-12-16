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
import io
import json
from datetime import date

import openpyxl

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestStatementsPack(AccountingKitTestCommon):
    """Annual Statement Pack of a fiscal year: the layout's
    reports with the year's dates (prior year beside the statements),
    Year at a Glance against the prior year, notes, sign-off; Draft while
    the year is open, Final once closed; the same in Excel; the fiscal
    year button; rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        y = cls.year
        Year = cls.env['kit.fiscal.year']
        cls.prior_year = Year.create({'company_id': cls.company.id, 'date_from': date(y - 1, 1, 1),
                                      'date_to': date(y - 1, 12, 31), 'name': 'Kit FY prior'})
        cls.fy = Year.create({'company_id': cls.company.id, 'date_from': date(y, 1, 1),
                              'date_to': date(y, 12, 31), 'name': 'Kit FY now'})
        cls.customer = cls.env['res.partner'].create({'name': 'Kit pack customer'})
        cls.invoice(date(y, 3, 10), 1000)
        cls.invoice(date(y - 1, 3, 10), 800)
        cls.layout = cls.env['account.statements.pack.layout'].create({
            'name': 'Kit pack layout', 'company_id': cls.company.id,
            'section_ids': [Command.create({'sequence': 1, 'section': 'balance_sheet'}),
                            Command.create({'sequence': 2, 'section': 'profit_loss'}),
                            Command.create({'sequence': 3, 'section': 'depreciation_summary'})],
            'note_ids': [Command.create({'title': 'Kit policies', 'body': '<p>Kit accrual basis</p>'})],
            'signatory_ids': [Command.create({'name': 'Kit Director', 'role': 'Director'})],
        })

    @classmethod
    def invoice(cls, day, amount):
        move = cls.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': cls.customer.id, 'invoice_date': day, 'date': day,
            'invoice_line_ids': [Command.create({'name': 'Kit', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        return move

    def pack(self, layout=None):
        return self.env['account.statements.pack'].create(
            {'fiscal_year_id': self.fy.id, 'layout_id': (layout or self.layout).id})

    def test_generate_draft_then_final(self):
        """Generate keeps the PDF: cover, In This Pack, Year at a Glance,
        the reports numbered, notes (own and automatic), Sign-Off; Draft
        while the year is open, Final after closing."""
        pack = self.pack()
        pack.action_generate()
        self.assertEqual(pack.status, 'draft')
        self.assertTrue(pack.pdf_name.endswith('.pdf'))
        html = pack.pdf_file.content.decode()
        for text in ('Annual Statement', 'In This Pack', 'Year at a Glance', 'Balance Sheet',
                     'Profit and Loss', 'Depreciation Summary', 'Notes to the Statements', 'Kit policies',
                     'Kit accrual basis', 'Year-end Closing', 'Sign-Off', 'Kit Director', 'DRAFT'):
            self.assertIn(text, html, text)
        parts = [part['title'] for part in pack._content()['parts']]
        self.assertEqual(parts, ['Year at a Glance', 'Balance Sheet', 'Profit and Loss', 'Depreciation Summary',
                                 'Notes to the Statements', 'Sign-Off'])
        (self.prior_year | self.fy).sudo()._close()
        pack.action_generate()
        self.assertEqual(pack.status, 'final')
        self.assertIn('FINAL', pack.pdf_file.content.decode())
        self.assertIn('The year is closed', pack._automatic_notes()[-1][1])

    def test_sections_are_the_reports(self):
        """A section has the rows of its report for the year; the prior
        year column comes with With Prior Year only."""
        pack = self.pack()
        section = pack._section_data('profit_loss')
        model, options = pack._section_report('profit_loss')
        own = self.env[model].with_company(self.company)._export_table(options)[1]
        self.assertEqual([row['cells'] for row in section['table']['rows']], [row['cells'] for row in own['rows']])
        self.assertEqual(len([c for c in section['table']['columns'] if c.get('num')]), 3)
        self.layout.with_prior_year = False
        section = pack._section_data('profit_loss')
        self.assertEqual(len([c for c in section['table']['columns'] if c.get('num')]), 1)
        self.assertEqual(pack._section_report('aged_payable')[1]['account_type'], 'payable')

    def test_year_at_a_glance(self):
        """Revenue of the year against the prior fiscal year with the
        change; receivables in days of revenue."""
        pack = self.pack()
        self.assertEqual(pack._prior_dates(), (self.prior_year.date_from, self.prior_year.date_to))
        rows = {row['key']: row for row in pack._glance()}
        before = pack._figures(self.fy.date_from, self.fy.date_to)['revenue']
        self.assertGreaterEqual(rows['revenue']['current'], 1000)
        self.assertEqual(rows['revenue']['current'], before)
        if rows['revenue']['prior'] == 800:
            self.assertEqual(rows['revenue']['change'], '+25.0 %')
        self.assertTrue(rows['revenue']['up'])
        self.assertTrue(rows['revenue']['good'])
        self.assertIsNone(rows['receivables']['good'])
        figures = pack._figures(self.fy.date_from, self.fy.date_to)
        self.assertAlmostEqual(figures['dso'], figures['receivables'] * 365 / figures['revenue'], places=2)

    def test_excel(self):
        """The workbook: Year at a Glance, a sheet per report, Notes."""
        pack = self.pack()
        stream = io.BytesIO()
        data = pack.action_export_xlsx()['data']
        self.env['account.statements.pack'].get_xlsx_report(
            json.loads(data['options']), type('Response', (), {'stream': stream})())
        book = openpyxl.load_workbook(io.BytesIO(stream.getvalue()))
        self.assertEqual(book.sheetnames, ['Year at a Glance', 'Balance Sheet', 'Profit and Loss',
                                           'Depreciation Summary', 'Notes to the Statements'])
        values = [cell.value for row in book['Notes to the Statements'].iter_rows() for cell in row]
        self.assertIn('Kit accrual basis', values)

    def test_fiscal_year_button_and_layouts(self):
        """The fiscal year button creates and generates a pack with the
        first layout, then opens it; an empty layout is refused."""
        self.layout.sequence = 0
        action = self.fy.action_open_statements_pack()
        pack = self.env['account.statements.pack'].browse(action['res_id'])
        self.assertTrue(pack.pdf_file)
        self.assertEqual(self.fy.statements_pack_count, 1)
        self.assertEqual(self.fy.action_open_statements_pack()['res_id'], pack.id)
        empty = self.env['account.statements.pack.layout'].create({'name': 'Kit empty', 'company_id': self.company.id})
        with self.assertRaises(UserError):
            self.pack(empty).action_generate()
        self.assertTrue(self.env.ref('base_accounting_kit.statements_pack_layout_standard').section_ids)

    def test_rights(self):
        """Read-only users read packs and layouts; accountants generate
        packs but do not change layouts."""
        pack = self.pack()
        users = {
            name: new_test_user(self.env, login='kit_pack_%s' % name, groups=group + ',base.group_user',
                                company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
            for name, group in (('ro', 'account.group_account_readonly'), ('acc', 'account.group_account_user'))}
        self.assertTrue(pack.with_user(users['ro']).name)
        with self.assertRaises(AccessError):
            self.env['account.statements.pack'].with_user(users['ro']).create(
                {'fiscal_year_id': self.prior_year.id, 'layout_id': self.layout.id})
        self.env['account.statements.pack'].with_user(users['acc']).create(
            {'fiscal_year_id': self.prior_year.id, 'layout_id': self.layout.id}).action_generate()
        with self.assertRaises(AccessError):
            self.layout.with_user(users['acc']).name = 'No'
