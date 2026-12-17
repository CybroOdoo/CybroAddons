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
from odoo.tests.common import TransactionCase


class TestProductTemplate(TransactionCase):
    """Test cases for product template website fields."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.product_template = cls.env['product.template'].create({
            'name': 'Test Product Template',
        })

        cls.product_variants = cls.product_template.product_variant_ids

    def test_price_call_default(self):
        """Check the default value of price_call."""
        self.assertFalse(
            self.product_template.price_call,
            "Price Call should be False by default."
        )

    def test_price_call_enable(self):
        """Check whether price_call can be enabled."""
        self.product_template.price_call = True

        self.assertTrue(
            self.product_template.price_call,
            "Price Call should be True."
        )

    def test_price_call_disable(self):
        """Check whether price_call can be disabled."""
        self.product_template.price_call = True
        self.product_template.price_call = False

        self.assertFalse(
            self.product_template.price_call,
            "Price Call should be False."
        )

    def test_website_hide_variants_default(self):
        """Check the default value of website_hide_variants."""
        self.assertFalse(
            self.product_template.website_hide_variants,
            "Website Hide Variants should be False by default."
        )

    def test_website_hide_variants_compute_all_hidden(self):
        """Check computed value when all variants are hidden."""
        self.product_variants.write({
            'website_hide_variants': True,
        })

        self.product_template._compute_website_hide_variants()

        self.assertTrue(
            self.product_template.website_hide_variants,
            "Template should be hidden when all variants are hidden."
        )

    def test_website_hide_variants_compute_one_visible(self):
        """Check computed value when one variant is visible."""
        self.assertTrue(
            len(self.product_variants) > 0,
            "At least one product variant should exist."
        )

        self.product_variants.write({
            'website_hide_variants': True,
        })

        self.product_variants[0].write({
            'website_hide_variants': False,
        })

        self.product_template._compute_website_hide_variants()

        self.assertFalse(
            self.product_template.website_hide_variants,
            "Template should be visible when at least one variant is visible."
        )

    def test_website_hide_variants_inverse_true(self):
        """Check inverse method when template is hidden."""
        self.product_template.write({
            'website_hide_variants': True,
        })

        self.assertTrue(
            all(self.product_variants.mapped('website_hide_variants')),
            "All variants should be hidden when template is hidden."
        )

    def test_website_hide_variants_inverse_false(self):
        """Check inverse method when template is visible."""
        self.product_template.product_variant_ids.write({
            'website_hide_variants': True,
        })

        self.product_template.write({
            'website_hide_variants': False,
        })

        self.assertFalse(
            any(self.product_variants.mapped('website_hide_variants')),
            "All variants should be visible when template is visible."
        )

    def test_website_hide_variants_compute_after_variant_update(self):
        """Check automatic recomputation after updating variants."""
        self.product_variants.write({
            'website_hide_variants': True,
        })

        self.assertTrue(
            self.product_template.website_hide_variants,
            "Template field should be recomputed as True."
        )

        self.product_variants.write({
            'website_hide_variants': False,
        })

        self.assertFalse(
            self.product_template.website_hide_variants,
            "Template field should be recomputed as False."
        )
