# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav P P  (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
################################################################################
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosOrderReport(TransactionCase):
    """Test the values passed to the PDF report template."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pos_report = cls.env[
            'report.pos_report_generator.pos_order_report'
        ]
        cls.company = cls.env.company

    def test_get_report_values_with_report_data(self):
        """Test report values when report data is available."""
        report_lines = [
            {'product': 'Product A', 'quantity': 2},
            {'product': 'Product B', 'quantity': 3},
        ]
        filters = {'date_from': '2026-01-01',
                   'date_to': '2026-01-31'}
        data = {
            'report_data': {
                'report_lines': report_lines,
                'filters': filters,
            }
        }

        result = self.pos_report.with_context(
            pos_order_report=True
        )._get_report_values([], data=data)

        self.assertEqual(
            result['report_main_line_data'], report_lines
        )
        self.assertEqual(result['Filters'], filters)
        self.assertEqual(result['company'], self.company)

    def test_get_report_values_without_report_data(self):
        """Test report values when report_data is missing."""
        data = {'test_key': 'test_value'}

        result = self.pos_report.with_context(
            pos_order_report=True
        )._get_report_values([], data=data)

        self.assertEqual(result, data)
        self.assertNotIn('report_main_line_data', result)
        self.assertNotIn('Filters', result)
        self.assertNotIn('company', result)

    def test_get_report_values_without_context(self):
        """Test report values when context flag is missing."""
        data = {
            'report_data': {
                'report_lines': [{'product': 'Product A'}],
                'filters': {'date': '2026-01-01'},
            }
        }

        result = self.pos_report.with_context(
            pos_order_report=False
        )._get_report_values([], data=data)

        self.assertIsNone(result)

    def test_get_report_values_preserves_existing_data(self):
        """Test that existing data is preserved after updating."""
        data = {
            'existing_key': 'existing_value',
            'report_data': {
                'report_lines': [{'quantity': 5}],
                'filters': {'state': 'paid'},
            }
        }

        result = self.pos_report.with_context(
            pos_order_report=True
        )._get_report_values([], data=data)

        self.assertEqual(
            result['existing_key'], 'existing_value'
        )
        self.assertEqual(
            result['report_main_line_data'],
            [{'quantity': 5}]
        )
        self.assertEqual(result['Filters'], {'state': 'paid'})
