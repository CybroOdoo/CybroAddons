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
"""Test suite for sales_report model."""
import io
from odoo import fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSalesReport(TransactionCase):
    """Test cases for sales.report model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Test Sales Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Report Product',
            'type': 'consu',
            'lst_price': 100.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 2.0,
                'price_unit': 100.0,
            })],
        })
        cls.report = cls.env['sales.report'].create({
            'report_type': 'report_by_order',
            'date_from': fields.Datetime.now(),
            'date_to': fields.Datetime.now(),
        })

    def test_sales_report_create_and_write(self):
        """Test creating and modifying sales.report record."""
        self.assertEqual(self.report.report_type, 'report_by_order')
        self.report.write({'report_type': 'report_by_product'})
        self.assertEqual(self.report.report_type, 'report_by_product')

    def test_get_filter_and_data(self):
        """Test get_filter and get_filter_data for all report types."""
        types = [
            'report_by_order',
            'report_by_order_detail',
            'report_by_product',
            'report_by_categories',
            'report_by_salesperson',
            'report_by_state',
        ]
        for r_type in types:
            self.report.write({'report_type': r_type})
            f_data = self.report.get_filter_data(self.report.id)
            self.assertEqual(f_data.get('report_type'), r_type)
            filters = self.report.get_filter(self.report.id)
            self.assertIn('report_type', filters)

    def test_get_filter_data(self):
        """Test get_filter_data returns filter dictionary for report record."""
        data = self.report.get_filter_data(self.report.id)
        self.assertIn('report_type', data)

    def test_sale_report_client_action(self):
        """Test sale_report() method returns valid client action dictionary."""
        self.report.write({'report_type': 'report_by_order'})
        res = self.env['sales.report'].sale_report(self.report.id)
        self.assertEqual(res.get('type'), 'ir.actions.client')
        self.assertEqual(res.get('tag'), 's_r')
        self.assertIn('orders', res)
        self.assertIn('filters', res)

    def test_get_report_sub_lines_all_types(self):
        """Test _get_report_sub_lines for various report types."""
        types = [
            'report_by_order',
            'report_by_order_detail',
            'report_by_product',
            'report_by_categories',
            'report_by_salesperson',
            'report_by_state',
        ]
        for r_type in types:
            data = {
                'report_type': r_type,
                'date_from': False,
                'date_to': False,
            }
            sub_lines = self.report._get_report_sub_lines(data)
            self.assertIsInstance(sub_lines, list)

    def test_get_report_sub_lines_with_date_filters(self):
        """Test _get_report_sub_lines with date_from and date_to parameters."""
        types = [
            'report_by_order',
            'report_by_order_detail',
            'report_by_product',
            'report_by_categories',
            'report_by_salesperson',
            'report_by_state',
        ]
        for r_type in types:
            data = {
                'report_type': r_type,
                'date_from': '2026-01-01 00:00:00',
                'date_to': '2026-12-31 23:59:59',
            }
            sub_lines = self.report._get_report_sub_lines(data)
            self.assertIsInstance(sub_lines, list)

    def test_get_report_total_value(self):
        """Test _get_report_total_value method for various report types with and without dates."""
        for r_type in ['report_by_order', 'report_by_order_detail', 'report_by_product', 'other']:
            data = {
                'report_type': r_type,
                'date_from': '2026-01-01 00:00:00',
                'date_to': '2026-12-31 23:59:59',
            }
            totals = self.report._get_report_total_value(data, report=[])
            if r_type == 'other':
                self.assertFalse(totals)
            else:
                self.assertIsInstance(totals, list)

    def test_get_report_values(self):
        """Test _get_report_values method for various report types."""
        types = [
            'report_by_order',
            'report_by_order_detail',
            'report_by_product',
            'report_by_categories',
            'report_by_salesperson',
            'report_by_state',
            False,
        ]
        for r_type in types:
            data = {
                'model': 'sales.report',
                'report_type': r_type,
                'date_from': False,
                'date_to': False,
            }
            values = self.report._get_report_values(data)
            self.assertIn('SALE', values)
            self.assertIn('sale_main', values)

    def test_get_xlsx_report_all_types(self):
        """Test xlsx report generation across all 6 report types."""
        # 1. Report By Order
        mock_response = MockResponse()
        data_order = {
            'report_type': 'Report By Order',
            'report_lines': [
                {
                    'id': self.order.id,
                    'number': self.order.name,
                    'date_order': str(self.order.date_order),
                    'customer': self.partner.name,
                    'sales_man': self.env.user.name,
                    'sum': 2.0,
                    'amount_total': 200.0,
                }
            ],
            'filters': {'report_type': 'Report By Order'},
        }
        self.report.get_xlsx_report(data_order, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

        # 2. Report By Order Detail
        mock_response_detail = MockResponse()
        data_detail = {
            'report_type': 'Report By Order Detail',
            'report_lines': [
                {
                    'number': self.order.name,
                    'date_order': str(self.order.date_order),
                    'customer': self.partner.name,
                    'company': self.env.company.name,
                    'salesman': self.env.user.name,
                    'product': {'name': 'Report Product'},
                    'default_code': 'PROD01',
                    'product_uom_qty': 2.0,
                    'price_subtotal': 200.0,
                    'amount_total': 200.0,
                }
            ],
            'filters': {'report_type': 'Report By Order Detail'},
        }
        self.report.get_xlsx_report(data_detail, mock_response_detail)
        self.assertGreater(len(mock_response_detail.stream.getvalue()), 0)

        # 3. Report By Product
        mock_response_product = MockResponse()
        data_product = {
            'report_type': 'Report By Product',
            'report_lines': [
                {
                    'product': {'name': 'Report Product'},
                    'category': 'All',
                    'default_code': 'PROD01',
                    'product_uom_qty': 2.0,
                    'amount_total': 200.0,
                }
            ],
            'filters': {'report_type': 'Report By Product'},
        }
        self.report.get_xlsx_report(data_product, mock_response_product)
        self.assertGreater(len(mock_response_product.stream.getvalue()), 0)

        # 4. Report By Categories
        mock_response_categ = MockResponse()
        data_categ = {
            'report_type': 'Report By Categories',
            'report_lines': [
                {
                    'name': 'All / Saleable',
                    'qty': 10.0,
                    'amount_total': 1000.0,
                }
            ],
            'filters': {'report_type': 'Report By Categories'},
        }
        self.report.get_xlsx_report(data_categ, mock_response_categ)
        self.assertGreater(len(mock_response_categ.stream.getvalue()), 0)

        # 5. Report By Sales Person
        mock_response_salesperson = MockResponse()
        data_salesperson = {
            'report_type': 'Report By Sales Person',
            'report_lines': [
                {
                    'name': self.env.user.name,
                    'order': 5,
                    'qty': 15.0,
                    'amount': 1500.0,
                }
            ],
            'filters': {'report_type': 'Report By Sales Person'},
        }
        self.report.get_xlsx_report(data_salesperson, mock_response_salesperson)
        self.assertGreater(len(mock_response_salesperson.stream.getvalue()), 0)

        # 6. Report By State
        mock_response_state = MockResponse()
        data_state = {
            'report_type': 'Report By State',
            'report_lines': [
                {'state': 'draft', 'count': 2, 'qty': 4.0, 'amount': 400.0},
                {'state': 'sent', 'count': 1, 'qty': 2.0, 'amount': 200.0},
                {'state': 'sale', 'count': 3, 'qty': 6.0, 'amount': 600.0},
            ],
            'filters': {'report_type': 'Report By State'},
        }
        self.report.get_xlsx_report(data_state, mock_response_state)
        self.assertGreater(len(mock_response_state.stream.getvalue()), 0)

    def test_get_security_filter(self):
        """Test _get_security_filter returns WHERE clauses and parameters."""
        where, params = self.report._get_security_filter('so')
        self.assertTrue(where)
        self.assertTrue(params)
        self.assertIn('so.company_id IN %s', where[0])

        where_sale, params_sale = self.report._get_security_filter('sale_order')
        self.assertTrue(where_sale)
        self.assertTrue(params_sale)
        self.assertIn('sale_order.company_id IN %s', where_sale[0])

    def test_sale_report(self):
        """Direct test case for SalesReport.sale_report."""
        return self.test_sale_report_client_action()

    def test_get_filter(self):
        """Direct test case for SalesReport.get_filter."""
        return self.test_get_filter_and_data()

    def test_get_xlsx_report(self):
        """Direct test case for SalesReport.get_xlsx_report."""
        return self.test_get_xlsx_report_all_types()

    def test_get_report_sub_lines(self):
        """Direct test case for SalesReport._get_report_sub_lines."""
        return self.test_get_report_sub_lines_all_types()

    def test__get_report_sub_lines(self):
        """Alias test case for SalesReport._get_report_sub_lines."""
        return self.test_get_report_sub_lines_all_types()

    def test__get_security_filter(self):
        """Alias test case for SalesReport._get_security_filter."""
        return self.test_get_security_filter()

    def test__get_report_total_value(self):
        """Alias test case for SalesReport._get_report_total_value."""
        return self.test_get_report_total_value()

    def test__get_report_values(self):
        """Alias test case for SalesReport._get_report_values."""
        return self.test_get_report_values()
