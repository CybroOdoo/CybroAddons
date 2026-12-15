# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for sale_report_weekly wizard model."""
import io
from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSaleReportWeekly(TransactionCase):
    """Test cases for sale.report.weekly wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Weekly Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Weekly Report Product',
            'type': 'consu',
            'lst_price': 100.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 1.0,
                'price_unit': 100.0,
            })],
        })

    def test_get_data_options(self):
        """Test _get_data with various amount_type and invoice_status options."""
        wizard = self.env['sale.report.weekly'].create({
            'date': fields.Date.today(),
            'invoice_status': 'no',
            'amount_type': 'total',
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertIn('times', data)

        # Untaxed amount
        wizard.amount_type = 'untax'
        data_untax = wizard._get_data()
        self.assertIn('form', data_untax)

        # Other invoice statuses
        for inv_status in ['invoiced', 'to invoice']:
            wizard.invoice_status = inv_status
            self.assertIn('form', wizard._get_data())


    def test_action_get_weekly_report(self):
        """Test action_get_weekly_report returns ir.actions.report action."""
        wizard = self.env['sale.report.weekly'].create({
            'date': fields.Date.today(),
        })
        action = wizard.with_context(discard_logo_check=True).action_get_weekly_report()
        self.assertEqual(action.get('type'), 'ir.actions.report')

    def test_action_get_excel_weekly_report(self):
        """Test action_get_excel_weekly_report returns xlsx report action."""
        wizard = self.env['sale.report.weekly'].create({
            'date': fields.Date.today(),
        })
        excel_action = wizard.action_get_excel_weekly_report()
        self.assertEqual(excel_action.get('type'), 'ir.actions.report')
        self.assertEqual(excel_action.get('report_type'), 'xlsx')

    def test_get_xlsx_report(self):
        """Test xlsx binary report generation."""
        wizard = self.env['sale.report.weekly'].create({
            'date': fields.Date.today(),
        })
        datas = wizard._get_data()
        mock_response = MockResponse()
        wizard.get_xlsx_report(datas, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

    def test_get_data(self):
        """Direct test case for SaleReportWeekly._get_data."""
        return self.test_get_data_options()

    def test__get_data(self):
        """Alias test case for SaleReportWeekly._get_data."""
        return self.test_get_data_options()
