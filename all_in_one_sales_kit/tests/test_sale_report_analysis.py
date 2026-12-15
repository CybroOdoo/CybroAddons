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
"""Test suite for sale_report_analysis wizard model."""
import io
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSaleReportAnalysis(TransactionCase):
    """Test cases for sale.report.analysis wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Analysis Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Analysis Report Product',
            'type': 'consu',
            'lst_price': 80.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 3.0,
                'price_unit': 80.0,
            })],
        })

    def test_get_data_by_sale(self):
        """Test _get_data with print_type='sale'."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
            'print_type': 'sale',
            'status': 'all',
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertEqual(data.get('type'), 'sale')

    def test_get_data_by_product(self):
        """Test _get_data with print_type='product'."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
            'product_ids': [(4, self.product.id)],
            'print_type': 'product',
            'status': 'draft',
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertEqual(data.get('type'), 'product')

    def test_action_get_analysis_report(self):
        """Test action_get_analysis_report returns ir.actions.report action."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        action = wizard.with_context(discard_logo_check=True).action_get_analysis_report()
        self.assertEqual(action.get('type'), 'ir.actions.report')

    def test_action_get_excel_analysis_report(self):
        """Test action_get_excel_analysis_report returns xlsx report action."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        excel_action = wizard.action_get_excel_analysis_report()
        self.assertEqual(excel_action.get('type'), 'ir.actions.report')
        self.assertEqual(excel_action.get('report_type'), 'xlsx')

    def test_get_xlsx_report(self):
        """Test xlsx binary report generation."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        datas = wizard._get_data()
        mock_response = MockResponse()
        wizard.get_xlsx_report(datas, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

    def test_get_total_paid_amount(self):
        """Test _get_total_paid_amount calculation."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        # Empty invoices
        total = wizard._get_total_paid_amount([])
        self.assertEqual(total, 0)

    def test_get_filtered(self):
        """Test _get_filtered method."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
            'product_ids': [(4, self.product.id)],
        })
        filtered_orders = wizard._get_filtered([self.order])
        self.assertIn(self.order, filtered_orders)

    def test_get_filtered_order_line(self):
        """Test _get_filtered_order_line method."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
            'product_ids': [(4, self.product.id)],
        })
        filtered_lines = wizard._get_filtered_order_line(self.order.order_line)
        self.assertEqual(len(filtered_lines), len(self.order.order_line))

    def test_get_customers(self):
        """Test _get_customers returns customer dictionary list."""
        wizard = self.env['sale.report.analysis'].create({
            'customer_ids': [(4, self.partner.id)],
        })
        customers = wizard._get_customers()
        self.assertEqual(len(customers), 1)
        self.assertEqual(customers[0]['id'], self.partner)


    def test_get_data(self):
        """Direct test case for SaleReportAnalysis._get_data."""
        return self.test_get_data_by_sale()

    def test__get_data(self):
        """Alias test case for SaleReportAnalysis._get_data."""
        return self.test_get_data_by_sale()

    def test__get_total_paid_amount(self):
        """Alias test case for SaleReportAnalysis._get_total_paid_amount."""
        return self.test_get_total_paid_amount()

    def test__get_filtered_order_line(self):
        """Alias test case for SaleReportAnalysis._get_filtered_order_line."""
        return self.test_get_filtered_order_line()

    def test__get_filtered(self):
        """Alias test case for SaleReportAnalysis._get_filtered."""
        return self.test_get_filtered()

    def test__get_customers(self):
        """Alias test case for SaleReportAnalysis._get_customers."""
        return self.test_get_customers()
