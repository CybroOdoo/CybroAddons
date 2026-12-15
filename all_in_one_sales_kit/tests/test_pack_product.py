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
"""Test suite for pack_product model."""
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestPackProduct(TransactionCase):
    """Test cases for pack.product model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Component Product A',
            'is_storable': True,
            'lst_price': 50.0,
        })
        cls.pack_template = cls.env['product.template'].create({
            'name': 'Pack Product Template',
            'is_storable': True,
        })
        cls.pack_product = cls.env['pack.product'].create({
            'product_id': cls.product.id,
            'product_tmpl_id': cls.pack_template.id,
            'quantity': 2,
        })

    def test_compute_price(self):
        """Test pack.product price calculation based on quantity and lst_price."""
        self.pack_product._compute_price()
        self.assertEqual(self.pack_product.price, 100.0)
        self.pack_product.quantity = 3
        self.pack_product._compute_price()
        self.assertEqual(self.pack_product.price, 150.0)

    def test_onchange_quantity(self):
        """Test _onchange_quantity updates price."""
        self.pack_product.quantity = 4
        self.pack_product._onchange_quantity()
        self.assertEqual(self.pack_product.price, 200.0)

    def test_check_quantity(self):
        """Test negative quantity raises ValidationError via _check_quantity."""
        self.pack_product._check_quantity()
        with self.assertRaises(ValidationError):
            self.pack_product.quantity = -1
            self.pack_product._check_quantity()

    def test_compute_qty_available(self):
        """Test _compute_qty_available when location is set and not set."""
        # When pack_location_id is False
        self.pack_template.pack_location_id = False
        self.pack_product._compute_qty_available()
        self.assertFalse(self.pack_product.qty_available)

        # When pack_location_id is set
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        if warehouse:
            self.pack_template.pack_location_id = warehouse.lot_stock_id.id
            self.env['stock.quant'].create({
                'product_id': self.product.id,
                'location_id': warehouse.lot_stock_id.id,
                'quantity': 15.0,
            })
            self.pack_product._compute_qty_available()
            self.assertEqual(self.pack_product.qty_available, 15.0)

    def test__compute_qty_available(self):
        """Alias test case for PackProduct._compute_qty_available."""
        return self.test_compute_qty_available()

    def test__compute_price(self):
        """Alias test case for PackProduct._compute_price."""
        return self.test_compute_price()

    def test__onchange_quantity(self):
        """Alias test case for PackProduct._onchange_quantity."""
        return self.test_onchange_quantity()

    def test__check_quantity(self):
        """Alias test case for PackProduct._check_quantity."""
        return self.test_check_quantity()
