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
"""Test suite for sale_order_report parser abstract model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSaleOrderReport(TransactionCase):
    """Test cases for report.all_in_one_sales_kit.sale_order_report model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.report_model = cls.env['report.all_in_one_sales_kit.sale_order_report']

    def test_get_report_values(self):
        """Test _get_report_values ignores report lines sent from the client."""
        data = {
            'report_data': {
                'report_lines': [
                    {'number': 'SO001', 'amount_total': 150.0},
                    {'number': 'SO002', 'amount_total': 250.0},
                ],
                'filters': {'report_type': 'Report By Order'},
            }
        }
        res = self.report_model.with_context(sale_order_report=True)._get_report_values([], data=data)
        self.assertIsNotNone(res)
        self.assertEqual(res.get('total_amount'), 0)
        self.assertEqual(res.get('report_main_line_data'), [])
        self.assertEqual(res.get('Filters'), {})
        self.assertEqual(res.get('company'), self.env.company)

    def test_get_report_values_without_context(self):
        """Test _get_report_values returns valid dictionary even without sale_order_report context."""
        res = self.report_model._get_report_values([], data={})
        self.assertIsNotNone(res)
        self.assertIsInstance(res, dict)
        self.assertEqual(res.get('company'), self.env.company)

    def test__get_report_values(self):
        """Alias test case for SaleOrderReport._get_report_values."""
        return self.test_get_report_values()
