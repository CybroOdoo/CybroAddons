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
"""Test suite for select_product_pack wizard model."""
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSelectProductPack(TransactionCase):
    """Test cases for select.product.pack wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Customer Test Pack Select'})
        cls.component = cls.env['product.product'].create({
            'name': 'Component Item In Pack',
            'type': 'consu',
            'lst_price': 50.0,
        })
        cls.pack_tmpl = cls.env['product.template'].create({
            'name': 'Special Bundle Pack',
            'is_pack': True,
            'type': 'consu',
            'description_sale': 'Bundle extra description',
            'pack_products_ids': [(0, 0, {
                'product_id': cls.component.id,
                'quantity': 2,
            })],
        })
        cls.pack_product = cls.pack_tmpl.product_variant_id
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
        })

    def test_action_add_pack_order(self):
        """Test action_add_pack_order adds line to sale.order."""
        wizard = self.env['select.product.pack'].with_context(active_id=self.order.id).create({
            'product_id': self.pack_product.id,
            'quantity': 3,
        })
        wizard.action_add_pack_order()

        line = self.env['sale.order.line'].search([
            ('order_id', '=', self.order.id),
            ('product_id', '=', self.pack_product.id),
        ])
        self.assertTrue(line)
        self.assertEqual(line.product_uom_qty, 3)
        self.assertIn('Special Bundle Pack', line.name)

    def test_check_positive_qty(self):
        """Test negative quantity raises ValidationError via _check_positive_qty."""
        valid_wizard = self.env['select.product.pack'].create({
            'product_id': self.pack_product.id,
            'quantity': 2,
        })
        valid_wizard._check_positive_qty()

        with self.assertRaises(ValidationError):
            self.env['select.product.pack'].create({
                'product_id': self.pack_product.id,
                'quantity': -2,
            })

    def test_action_add_pack_order_without_description_sale(self):
        """Test action_add_pack_order when product has no description_sale."""
        pack_tmpl = self.env['product.template'].create({
            'name': 'Bundle Pack Without Description',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 1,
            })],
        })
        wizard = self.env['select.product.pack'].with_context(active_id=self.order.id).create({
            'product_id': pack_tmpl.product_variant_id.id,
            'quantity': 1,
        })
        wizard.action_add_pack_order()
        line = self.env['sale.order.line'].search([
            ('order_id', '=', self.order.id),
            ('product_id', '=', pack_tmpl.product_variant_id.id),
        ])
        self.assertTrue(line)
        self.assertEqual(line.name, 'Bundle Pack Without Description')


    def test__check_positive_qty(self):
        """Alias test case for SelectProductPack._check_positive_qty."""
        return self.test_check_positive_qty()
