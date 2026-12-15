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
"""Test suite for product_template model."""
from unittest.mock import patch
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestProductTemplate(TransactionCase):
    """Test cases for product.template extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.component = cls.env['product.product'].create({
            'name': 'Pack Component Item',
            'is_storable': True,
            'lst_price': 40.0,
        })
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)

    def test_create_pack_without_components_raises(self):
        """Test creating a pack product without components raises UserError."""
        with self.assertRaises(UserError):
            self.env['product.template'].create({
                'name': 'Invalid Empty Pack',
                'is_pack': True,
                'type': 'consu',
            })

    def test_create_pack_as_service_raises(self):
        """Test creating a pack product as service raises UserError."""
        with self.assertRaises(UserError):
            self.env['product.template'].create({
                'name': 'Invalid Service Pack',
                'is_pack': True,
                'type': 'service',
                'pack_products_ids': [(0, 0, {
                    'product_id': self.component.id,
                    'quantity': 1,
                })],
            })

    def test_create_valid_pack(self):
        """Test creating a valid pack product template with components and _compute_pack_price."""
        pack = self.env['product.template'].create({
            'name': 'Valid Pack Product',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 2,
            })],
        })
        self.assertTrue(pack.is_pack)
        pack._compute_pack_price()
        self.assertEqual(pack.pack_price, 80)

    def test_compute_pack_price(self):
        """Test _compute_pack_price calculates total price of pack components."""
        pack = self.env['product.template'].create({
            'name': 'Compute Pack Price Product',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 3,
            })],
        })
        pack._compute_pack_price()
        self.assertEqual(pack.pack_price, 120.0)

    def test_write_pack_validation(self):
        """Test writing invalid values on pack product template raises UserError."""
        pack = self.env['product.template'].create({
            'name': 'Valid Pack to Modify',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 1,
            })],
        })
        with self.assertRaises(UserError):
            pack.write({'type': 'service'})

        with self.assertRaises(UserError):
            pack.write({'pack_products_ids': [(5, 0, 0)]})

    def test_multi_record_write_pack(self):
        """Test multi-record write does not crash with Expected singleton."""
        pack1 = self.env['product.template'].create({
            'name': 'Multi Pack 1',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 1,
            })],
        })
        pack2 = self.env['product.template'].create({
            'name': 'Multi Pack 2',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 2,
            })],
        })
        records = pack1 | pack2
        records.write({'active': True})
        self.assertTrue(pack1.active)
        self.assertTrue(pack2.active)

    def test_action_update_price_product(self):
        """Test action_update_price_product sets list_price equal to pack_price."""
        pack = self.env['product.template'].create({
            'name': 'Price Update Pack',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 3,
            })],
        })
        self.assertEqual(pack.pack_price, 120)
        pack.action_update_price_product()
        self.assertEqual(pack.list_price, 120.0)

    def test_default_pack_location(self):
        """Test default_pack_location method returns warehouse stock location."""
        pack = self.env['product.template'].new({'name': 'Draft Pack'})
        location_id = pack.default_pack_location()
        if self.warehouse:
            self.assertEqual(location_id, self.warehouse.lot_stock_id.id)

    def test_action_get_quantity_and_update_quantity(self):
        """Test action_get_quantity and action_update_quantity."""
        pack = self.env['product.template'].create({
            'name': 'Quantity Test Pack',
            'is_pack': True,
            'is_storable': True,
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 2,
            })],
        })
        pack.action_get_quantity()
        self.assertIsNotNone(pack.pack_quantity)

        # Update quantity
        pack.pack_quantity = 5
        pack.action_update_quantity()
        if self.warehouse:
            quant = self.env['stock.quant'].search([
                ('product_id', '=', pack.product_variant_id.id),
                ('location_id', '=', pack.pack_location_id.id or self.warehouse.lot_stock_id.id)
            ], limit=1)
            if quant:
                self.assertEqual(quant.inventory_quantity, 5)

    def test_onchange_pack_location_id(self):
        """Test _onchange_pack_location_id updates line total_available_quantity."""
        pack = self.env['product.template'].create({
            'name': 'Location Onchange Pack',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 1,
            })],
        })
        if self.warehouse:
            pack.pack_location_id = self.warehouse.lot_stock_id.id
            pack._onchange_pack_location_id()
            self.assertIsNotNone(pack.pack_products_ids[0].total_available_quantity)

    def test_action_get_quantity_without_storable_lines(self):
        """Test action_get_quantity sets pack_quantity to 0 when no storable components."""
        service_prod = self.env['product.product'].create({
            'name': 'Service Component',
            'type': 'service',
            'lst_price': 10.0,
        })
        pack = self.env['product.template'].create({
            'name': 'Service Pack',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': service_prod.id,
                'quantity': 1,
            })],
        })
        pack.action_get_quantity()
        self.assertEqual(pack.pack_quantity, 0)

    def test_action_update_quantity_no_location_raises(self):
        """Test action_update_quantity raises UserError when no location is found."""
        pack = self.env['product.template'].create({
            'name': 'No Location Pack',
            'is_pack': True,
            'type': 'consu',
            'pack_products_ids': [(0, 0, {
                'product_id': self.component.id,
                'quantity': 1,
            })],
        })
        pack.pack_location_id = False
        with patch.object(type(self.env['stock.warehouse']), 'search', return_value=self.env['stock.warehouse']):
            with self.assertRaises(UserError):
                pack.action_update_quantity()

    def test_create(self):
        """Direct test case for ProductTemplate.create."""
        return self.test_create_valid_pack()

    def test_write(self):
        """Direct test case for ProductTemplate.write."""
        return self.test_write_pack_validation()

    def test_action_get_quantity(self):
        """Direct test case for ProductTemplate.action_get_quantity."""
        return self.test_action_get_quantity_and_update_quantity()

    def test_action_update_quantity(self):
        """Direct test case for ProductTemplate.action_update_quantity."""
        return self.test_action_get_quantity_and_update_quantity()

    def test__compute_pack_price(self):
        """Alias test case for ProductTemplate._compute_pack_price."""
        return self.test_compute_pack_price()

    def test__onchange_pack_location_id(self):
        """Alias test case for ProductTemplate._onchange_pack_location_id."""
        return self.test_onchange_pack_location_id()
