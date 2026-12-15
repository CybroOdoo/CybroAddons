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
"""Test suite for res_config_settings model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):
    """Test cases for res.config.settings sales kit extensions."""

    def test_set_values(self):
        """Test setting sales kit configuration values in ir.config_parameter."""
        settings = self.env['res.config.settings'].create({
            'show_product_image_in_sale_report': True,
            'product_restriction': True,
            'check_stock': 'on_hand_quantity',
            'automate_invoice': True,
            'automate_validate_invoice': True,
            'automate_print_invoices': True,
        })
        settings.set_values()
        ICP = self.env['ir.config_parameter'].sudo()
        self.assertTrue(ICP.get_bool('sale_product_image.show_product_image_in_sale_report'))
        self.assertTrue(ICP.get_bool('sale_stock_restrict.product_restriction'))
        self.assertEqual(ICP.get_str('sale_stock_restrict.check_stock'), 'on_hand_quantity')
        self.assertTrue(ICP.get_bool('automate_invoice'))
        self.assertTrue(ICP.get_bool('automate_validate_invoice'))
        self.assertTrue(ICP.get_bool('automate_print_invoices'))

    def test_get_values(self):
        """Test retrieving sales kit configuration values."""
        settings = self.env['res.config.settings'].create({
            'show_product_image_in_sale_report': True,
            'product_restriction': True,
            'check_stock': 'forecast_quantity',
            'automate_invoice': True,
            'automate_validate_invoice': True,
            'automate_print_invoices': True,
        })
        settings.set_values()
        values = settings.get_values()
        self.assertTrue(values.get('show_product_image_in_sale_report'))
        self.assertTrue(values.get('product_restriction'))
        self.assertEqual(values.get('check_stock'), 'forecast_quantity')
        self.assertTrue(values.get('automate_invoice'))
        self.assertTrue(values.get('automate_validate_invoice'))
        self.assertTrue(values.get('automate_print_invoices'))
