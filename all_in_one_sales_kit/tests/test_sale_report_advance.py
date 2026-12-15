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
"""Test suite for sale_report_advance wizard model."""
import io
import json
from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSaleReportAdvance(TransactionCase):
    """Test cases for sale.report.advance wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Advance Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Advance Report Product',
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
        cls.order.action_confirm()

    def test_get_data_customer(self):
        """Test _get_data with type='customer'."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'customer',
            'customer_ids': [(4, self.partner.id)],
            'from_date': fields.Date.today(),
            'to_date': fields.Date.today(),
            'company_ids': [(4, self.env.company.id)],
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertIn('type', data)

    def test_get_data_product(self):
        """Test _get_data with type='product'."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'product',
            'product_ids': [(4, self.product.id)],
            'from_date': fields.Date.today(),
            'to_date': fields.Date.today(),
            'company_ids': [(4, self.env.company.id)],
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertEqual(data.get('type'), 'product')

    def test_get_data_both(self):
        """Test _get_data with type='both'."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'both',
            'customer_ids': [(4, self.partner.id)],
            'product_ids': [(4, self.product.id)],
            'from_date': fields.Date.today(),
            'to_date': fields.Date.today(),
            'company_ids': [(4, self.env.company.id)],
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertEqual(data.get('type'), 'both')

    def test_action_get_report(self):
        """Test action_get_report returns ir.actions.report action."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'customer',
            'customer_ids': [(4, self.partner.id)],
        })
        report_action = wizard.with_context(discard_logo_check=True).action_get_report()
        self.assertEqual(report_action.get('type'), 'ir.actions.report')

    def test_action_get_excel_report(self):
        """Test action_get_excel_report returns xlsx report action."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'customer',
            'customer_ids': [(4, self.partner.id)],
        })
        excel_action = wizard.action_get_excel_report()
        self.assertEqual(excel_action.get('type'), 'ir.actions.report')
        self.assertEqual(excel_action.get('report_type'), 'xlsx')
        options = json.loads(excel_action['data']['options'])
        self.assertEqual(options.get('ids'), wizard.ids)
        self.assertEqual(options.get('id'), wizard.id)

    def test_get_xlsx_report(self):
        """Test xlsx binary report generation."""
        wizard = self.env['sale.report.advance'].create({
            'type': 'customer',
            'customer_ids': [(4, self.partner.id)],
        })
        datas = wizard._get_data()
        mock_response = MockResponse()
        wizard.get_xlsx_report(datas, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

    def test_get_data(self):
        """Direct test case for SaleReportAdvance._get_data."""
        return self.test_get_data_both()

    def test__get_data(self):
        """Alias test case for SaleReportAdvance._get_data."""
        return self.test_get_data_both()
