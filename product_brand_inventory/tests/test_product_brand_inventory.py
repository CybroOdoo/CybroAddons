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
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
import base64

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestProductBrandInventory(TransactionCase):
    """Unit tests for Product Brand in Inventory."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.brand_alpha = cls.env['product.brand'].create({
            'name': 'Brand Alpha',
            'brand_image': base64.b64encode(b'fake-image-bytes').decode('ascii'),
        })
        cls.brand_beta = cls.env['product.brand'].create({
            'name': 'Brand Beta',
        })
        cls.product_a = cls.env['product.template'].create({
            'name': 'Branded Desk',
            'type': 'consu',
            'is_storable': True,
        })
        cls.product_b = cls.env['product.template'].create({
            'name': 'Branded Chair',
            'type': 'consu',
            'is_storable': True,
        })
        cls.product_unbranded = cls.env['product.template'].create({
            'name': 'Generic Lamp',
            'type': 'consu',
            'is_storable': True,
        })
        warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1
        )
        if warehouse:
            cls.stock_location = warehouse.lot_stock_id
        else:
            cls.stock_location = cls.env['stock.location'].create({
                'name': 'Test Stock Location',
                'usage': 'internal',
            })
        cls.basic_user = new_test_user(
            cls.env,
            login='brand_basic_user',
            groups='base.group_user',
        )

    def test_01_brand_creation_and_product_count(self):
        """Verify brand fields and product_count computation on assignment/unlinking."""
        brand = self.env['product.brand'].create({'name': 'Brand Gamma'})
        self.assertEqual(brand.name, 'Brand Gamma')
        self.assertFalse(brand.member_ids)
        self.assertEqual(brand.product_count, 0)

        self.product_a.brand_id = brand
        self.assertIn(self.product_a, brand.member_ids)
        self.assertEqual(brand.product_count, 1)

        brand.write({'member_ids': [Command.link(self.product_b.id)]})
        self.assertEqual(len(brand.member_ids), 2)
        self.assertEqual(brand.product_count, 2)

        self.product_a.brand_id = False
        self.assertEqual(len(brand.member_ids), 1)
        self.assertEqual(brand.product_count, 1)

    def test_02_product_template_brand_search_and_grouping(self):
        """Verify brand assignment on product.template, variant delegation, and grouping."""
        self.product_a.brand_id = self.brand_alpha
        self.product_b.brand_id = self.brand_beta

        self.assertEqual(
            self.product_a.product_variant_id.brand_id,
            self.brand_alpha,
        )

        alpha_products = self.env['product.template'].search([
            ('brand_id', '=', self.brand_alpha.id),
        ])
        self.assertEqual(alpha_products, self.product_a)

        grouped = self.env['product.template']._read_group(
            [('id', 'in', [self.product_a.id, self.product_b.id, self.product_unbranded.id])],
            groupby=['brand_id'],
            aggregates=['__count'],
        )
        counts_by_brand = {brand.id if brand else False: count for brand, count in grouped}
        self.assertEqual(counts_by_brand.get(self.brand_alpha.id), 1)
        self.assertEqual(counts_by_brand.get(self.brand_beta.id), 1)
        self.assertEqual(counts_by_brand.get(False), 1)

    def test_03_stock_quant_brand_propagation_and_grouping(self):
        """Verify stock.quant.brand_id reflects product brand and updates when changed."""
        self.product_a.brand_id = self.brand_alpha
        self.product_b.brand_id = self.brand_beta

        quant_a = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product_a.product_variant_id.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 10.0,
        })
        quant_a.action_apply_inventory()

        quant_b = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product_b.product_variant_id.id,
            'location_id': self.stock_location.id,
            'inventory_quantity': 5.0,
        })
        quant_b.action_apply_inventory()

        self.assertEqual(quant_a.brand_id, self.brand_alpha)
        self.assertEqual(quant_b.brand_id, self.brand_beta)

        found_alpha = self.env['stock.quant'].search([
            ('id', 'in', [quant_a.id, quant_b.id]),
            ('brand_id', '=', self.brand_alpha.id),
        ])
        self.assertEqual(found_alpha, quant_a)

        # Updating the product's brand updates the stored related brand_id on stock.quant
        self.product_a.brand_id = self.brand_beta
        self.env.flush_all()
        self.assertEqual(quant_a.brand_id, self.brand_beta)

        grouped = self.env['stock.quant']._read_group(
            [('id', 'in', [quant_a.id, quant_b.id])],
            groupby=['brand_id'],
            aggregates=['quantity:sum'],
        )
        qty_by_brand = {brand.id if brand else False: qty for brand, qty in grouped}
        self.assertEqual(qty_by_brand.get(self.brand_beta.id), 15.0)

    def test_04_product_brand_access_rights_and_unlink(self):
        """Verify ir.access.csv CRUD access for base.group_user and brand deletion behavior."""
        BrandUser = self.env['product.brand'].with_user(self.basic_user)
        user_brand = BrandUser.create({'name': 'User Created Brand'})
        self.assertEqual(user_brand.read(['name'])[0]['name'], 'User Created Brand')

        user_brand.write({'name': 'Updated User Brand'})
        self.assertEqual(user_brand.name, 'Updated User Brand')

        self.product_unbranded.brand_id = user_brand
        user_brand.unlink()
        self.assertFalse(user_brand.exists())
        self.assertFalse(self.product_unbranded.brand_id)

    def test_05_multi_recordset_product_count(self):
        """Verify _compute_product_count computes independent counts on multi-recordsets."""
        brand_empty = self.env['product.brand'].create({'name': 'Empty Brand'})
        (self.product_a | self.product_b).write({'brand_id': self.brand_alpha.id})
        self.product_unbranded.write({'brand_id': self.brand_beta.id})

        brands = self.brand_alpha | self.brand_beta | brand_empty
        brands._compute_product_count()

        self.assertEqual(self.brand_alpha.product_count, 2)
        self.assertEqual(self.brand_beta.product_count, 1)
        self.assertEqual(brand_empty.product_count, 0)

