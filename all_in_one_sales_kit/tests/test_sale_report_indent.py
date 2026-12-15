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
"""Test suite for sale_report_indent wizard model."""
import io
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class MockResponse:
    """Mock HTTP response object with a stream buffer."""
    def __init__(self):
        self.stream = io.BytesIO()


@tagged('post_install', '-at_install')
class TestSaleReportIndent(TransactionCase):
    """Test cases for sale.report.indent wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env['product.category'].create({'name': 'Indent Category'})
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Indent Report'})
        cls.product = cls.env['product.product'].create({
            'name': 'Indent Report Product',
            'type': 'consu',
            'categ_id': cls.category.id,
            'lst_price': 60.0,
        })
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [(0, 0, {
                'product_id': cls.product.id,
                'product_uom_qty': 5.0,
                'price_unit': 60.0,
            })],
        })

    def test_get_data(self):
        """Test _get_data returns expected indent report dictionary."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
            'status': 'all',
        })
        data = wizard._get_data()
        self.assertIn('form', data)
        self.assertIn('categ_id', data)

    def test_action_get_category_report(self):
        """Test action_get_category_report returns ir.actions.report."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        action = wizard.with_context(discard_logo_check=True).action_get_category_report()
        self.assertEqual(action.get('type'), 'ir.actions.report')

    def test_action_get_excel_category_report(self):
        """Test action_get_excel_category_report returns xlsx report action."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        excel_action = wizard.action_get_excel_category_report()
        self.assertEqual(excel_action.get('type'), 'ir.actions.report')
        self.assertEqual(excel_action.get('report_type'), 'xlsx')

    def test_get_xlsx_report(self):
        """Test xlsx binary report generation."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        datas = wizard._get_data()
        mock_response = MockResponse()
        wizard.get_xlsx_report(datas, mock_response)
        self.assertGreater(len(mock_response.stream.getvalue()), 0)

    def test_get_orders(self):
        """Test _get_orders method."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
            'status': 'all',
        })
        orders = wizard._get_orders(self.order.order_line)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]['product_id'], self.product.name)

    def test_get_customer_wise(self):
        """Test _get_customer_wise method."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        customer_wise = wizard._get_customer_wise(self.order.order_line)
        self.assertEqual(len(customer_wise), 1)
        self.assertEqual(customer_wise[0]['product_id'], self.product.name)

    def test_get_category(self):
        """Test _get_category returns list of category dicts."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        categories = wizard._get_category()
        self.assertEqual(len(categories), 1)
        self.assertEqual(categories[0]['id'], self.category)

    def test_get_customers(self):
        """Test _get_customers returns list of customer dicts."""
        wizard = self.env['sale.report.indent'].create({
            'customer_ids': [(4, self.partner.id)],
            'category_ids': [(4, self.category.id)],
        })
        customers = wizard._get_customers()
        self.assertEqual(len(customers), 1)
        self.assertEqual(customers[0]['id'], self.partner)

    def test_get_data_with_filters(self):
        """Test _get_data with various combinations of dates and company filters."""
        today = self.order.date_order.date()
        for from_d, to_d, comp in [
            (today, today, [self.env.company.id]),
            (False, today, [self.env.company.id]),
            (today, False, [self.env.company.id]),
            (today, today, False),
            (False, False, [self.env.company.id]),
            (False, today, False),
            (today, False, False),
        ]:
            vals = {
                'customer_ids': [(4, self.partner.id)],
                'category_ids': [(4, self.category.id)],
            }
            if from_d:
                vals['from_date'] = from_d
            if to_d:
                vals['to_date'] = to_d
            if comp:
                vals['company_ids'] = [(6, 0, comp)]
            wiz = self.env['sale.report.indent'].create(vals)
            data = wiz._get_data()
            self.assertIn('form', data)



    def test__get_data(self):
        """Alias test case for SaleReportIndent._get_data."""
        return self.test_get_data()

    def test__get_orders(self):
        """Alias test case for SaleReportIndent._get_orders."""
        return self.test_get_orders()

    def test__get_customer_wise(self):
        """Alias test case for SaleReportIndent._get_customer_wise."""
        return self.test_get_customer_wise()

    def test__get_category(self):
        """Alias test case for SaleReportIndent._get_category."""
        return self.test_get_category()

    def test__get_customers(self):
        """Alias test case for SaleReportIndent._get_customers."""
        return self.test_get_customers()
