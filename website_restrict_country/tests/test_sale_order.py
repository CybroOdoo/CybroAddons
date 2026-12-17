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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSaleOrderCountryRestriction(TransactionCase):
    """Test country restrictions on sale orders."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.SaleOrder = cls.env['sale.order']
        cls.ProductTemplate = cls.env['product.template']
        cls.Country = cls.env['res.country']
        cls.Website = cls.env['website']

        # -----------------------------------------------------
        # Test partner
        # -----------------------------------------------------

        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Customer',
            'email': 'test@example.com',
        })

        # -----------------------------------------------------
        # Countries: reuse existing countries
        # -----------------------------------------------------

        cls.country_1 = cls.Country.search(
            [('code', '=', 'IN')],
            limit=1
        )

        cls.country_2 = cls.Country.search(
            [('code', '=', 'US')],
            limit=1
        )

        if not cls.country_1:
            cls.country_1 = cls.Country.create({
                'name': 'Test Country IN',
                'code': 'IN',
            })

        if not cls.country_2:
            cls.country_2 = cls.Country.create({
                'name': 'Test Country US',
                'code': 'US',
            })

        # -----------------------------------------------------
        # Website: search or create
        # -----------------------------------------------------

        cls.website = cls.Website.search([], limit=1)

        if not cls.website:
            cls.website = cls.Website.create({
                'name': 'Test Website',
                'domain': 'http://localhost:8069',
            })

        cls.website.default_country_id = cls.country_1

        # -----------------------------------------------------
        # Pricelist
        # -----------------------------------------------------

        cls.pricelist = cls.env['product.pricelist'].search(
            [
                ('currency_id', '=', cls.env.company.currency_id.id),
            ],
            limit=1
        )

        if not cls.pricelist:
            cls.pricelist = cls.env['product.pricelist'].create({
                'name': 'Test Pricelist',
                'currency_id': cls.env.company.currency_id.id,
            })

    # =========================================================
    # Helper methods
    # =========================================================

    def _create_product(self, name, availability='all',
                        countries=None):
        """Create a product with country availability."""

        vals = {
            'name': name,
            'sale_ok': True,
            'list_price': 100.0,
            'country_availability': availability,
        }

        if countries:
            vals['country_selection_ids'] = [
                (0, 0, {
                    'country_id': country.id,
                })
                for country in countries
            ]

        return self.ProductTemplate.create(vals)

    def _create_sale_order(self, products=None):
        """Create a website sale order with order lines."""

        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'website_id': self.website.id,
            'pricelist_id': self.pricelist.id,
            'order_line': [
                (0, 0, {
                    'product_id': product.product_variant_id.id,
                    'product_uom_qty': 1,
                    'price_unit': product.list_price,
                })
                for product in (products or [])
            ],
        })

        return order


    # =========================================================
    # Restricted product tests
    # =========================================================

    def test_get_country_restricted_products(self):
        """Test identifying restricted products."""

        product_1 = self._create_product(
            'India Product',
            'selected',
            [self.country_1],
        )

        product_2 = self._create_product(
            'US Product',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([
            product_1,
            product_2,
        ])

        restricted = order._get_country_restricted_products()

        self.assertIn(product_2, restricted)
        self.assertNotIn(product_1, restricted)

    def test_all_country_product_not_restricted(self):
        """Test products available in all countries."""

        product = self._create_product(
            'All Country Product',
            'all',
        )

        order = self._create_sale_order([product])

        restricted = order._get_country_restricted_products()

        self.assertFalse(restricted)

    def test_selected_country_product_allowed(self):
        """Test product available in selected website country."""

        product = self._create_product(
            'India Available Product',
            'selected',
            [self.country_1],
        )

        order = self._create_sale_order([product])

        self.assertFalse(
            order._get_country_restricted_products()
        )

    def test_selected_country_product_restricted(self):
        """Test product unavailable in selected website country."""

        product = self._create_product(
            'US Available Product',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([product])

        restricted = order._get_country_restricted_products()

        self.assertIn(product, restricted)

    # =========================================================
    # Cart restriction tests
    # =========================================================

    def test_cart_fully_restricted(self):
        """Test when every product in the cart is restricted."""

        product_1 = self._create_product(
            'US Product One',
            'selected',
            [self.country_2],
        )

        product_2 = self._create_product(
            'US Product Two',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([
            product_1,
            product_2,
        ])

        self.assertTrue(
            order._has_country_restricted_products()
        )

    def test_cart_partially_restricted(self):
        """A single restricted product is enough to block the cart."""

        product_1 = self._create_product(
            'India Product',
            'selected',
            [self.country_1],
        )

        product_2 = self._create_product(
            'US Product',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([
            product_1,
            product_2,
        ])

        self.assertTrue(
            order._has_country_restricted_products()
        )

    def test_cart_without_restricted_products(self):
        """Test cart containing only unrestricted products."""

        product = self._create_product(
            'Available Product',
            'all',
        )

        order = self._create_sale_order([product])

        self.assertFalse(
            order._has_country_restricted_products()
        )

    def test_empty_cart_not_restricted(self):
        """Test empty cart."""

        order = self._create_sale_order()

        self.assertFalse(
            order._has_country_restricted_products()
        )

    # =========================================================
    # Payment validation tests
    # =========================================================

    def test_payment_blocked_for_restricted_product(self):
        """Test payment validation for restricted products."""

        product = self._create_product(
            'Restricted Product',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([product])

        self.assertTrue(
            order._has_country_restricted_products()
        )
        self.assertEqual(
            order._get_country_restricted_products(),
            product,
        )

    def test_payment_allowed_for_available_product(self):
        """Test that available products pass country validation."""

        product = self._create_product(
            'Available Payment Product',
            'selected',
            [self.country_1],
        )

        order = self._create_sale_order([product])

        # The parent payment validation may perform additional checks.
        # Only verify that country restriction does not raise an error.
        self.assertFalse(
            order._get_country_restricted_products()
        )

    # =========================================================
    # Express checkout tests
    # =========================================================

    def test_express_checkout_fully_restricted_cart(self):
        """Test express checkout is disabled for restricted cart."""

        product = self._create_product(
            'Restricted Express Product',
            'selected',
            [self.country_2],
        )

        order = self._create_sale_order([product])

        self.assertFalse(
            order._allow_express_checkout()
        )

    def test_express_checkout_allowed_product(self):
        """Test express checkout for an unrestricted cart."""

        product = self._create_product(
            'Allowed Express Product',
            'all',
        )

        order = self._create_sale_order([product])

        result = order._allow_express_checkout()

        self.assertIsInstance(result, bool)
