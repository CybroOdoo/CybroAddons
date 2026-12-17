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


class TestProductProduct(TransactionCase):
    """Test cases for hiding product variants on website."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({
            'name': 'Test Product',
        })

    def test_website_hide_variants_default(self):
        """Check that website_hide_variants is False by default."""
        self.assertFalse(
            self.product.website_hide_variants,
            "The website_hide_variants field should be False by default."
        )

    def test_website_hide_variants_enable(self):
        """Check that the variant can be hidden on the website."""
        self.product.website_hide_variants = True

        self.assertTrue(
            self.product.website_hide_variants,
            "The website_hide_variants field should be True."
        )

    def test_website_hide_variants_disable(self):
        """Check that the variant can be displayed on the website."""
        self.product.website_hide_variants = True
        self.product.website_hide_variants = False

        self.assertFalse(
            self.product.website_hide_variants,
            "The website_hide_variants field should be False."
        )

    def test_website_hide_variants_persistence(self):
        """Check that the field value is stored correctly."""
        self.product.write({
            'website_hide_variants': True,
        })

        product = self.env['product.product'].browse(self.product.id)

        self.assertTrue(
            product.website_hide_variants,
            "The website_hide_variants value should be persisted."
        )
