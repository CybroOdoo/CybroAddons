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
class TestProductTemplate(TransactionCase):
    """Test cases for product.template country availability."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.ProductTemplate = cls.env['product.template']
        cls.CountryDetails = cls.env['country.details']
        cls.Country = cls.env['res.country']

        # Reuse existing countries to avoid duplicate country codes.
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
                'name': 'Test Country 1',
                'code': 'IN',
            })

        if not cls.country_2:
            cls.country_2 = cls.Country.create({
                'name': 'Test Country 2',
                'code': 'US',
            })

    def test_default_country_availability(self):
        """Check default country availability is all."""

        product = self.ProductTemplate.create({
            'name': 'Test Product',
        })

        self.assertEqual(product.country_availability, 'all')

    def test_country_availability_all(self):
        """Check setting country availability to all."""

        product = self.ProductTemplate.create({
            'name': 'All Countries Product',
            'country_availability': 'all',
        })

        self.assertEqual(product.country_availability, 'all')

    def test_country_availability_selected(self):
        """Check setting country availability to selected."""

        product = self.ProductTemplate.create({
            'name': 'Selected Countries Product',
            'country_availability': 'selected',
        })

        self.assertEqual(product.country_availability, 'selected')

    def test_create_product_with_selected_countries(self):
        """Check product creation with selected countries."""

        product = self.ProductTemplate.create({
            'name': 'Country Specific Product',
            'country_availability': 'selected',
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_1.id,
                }),
                (0, 0, {
                    'country_id': self.country_2.id,
                }),
            ],
        })

        self.assertEqual(product.country_availability, 'selected')
        self.assertEqual(len(product.country_selection_ids), 2)

        selected_countries = product.country_selection_ids.mapped(
            'country_id'
        )

        self.assertIn(self.country_1, selected_countries)
        self.assertIn(self.country_2, selected_countries)

    def test_country_details_product_relationship(self):
        """Check country details are linked to the correct product."""

        product = self.ProductTemplate.create({
            'name': 'Relationship Test Product',
            'country_availability': 'selected',
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_1.id,
                }),
            ],
        })

        country_detail = product.country_selection_ids

        self.assertEqual(
            country_detail.product_tmpl_id,
            product
        )

    def test_multiple_products_country_selection(self):
        """Check country selections are independent for products."""

        product_1 = self.ProductTemplate.create({
            'name': 'Product One',
            'country_availability': 'selected',
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_1.id,
                }),
            ],
        })

        product_2 = self.ProductTemplate.create({
            'name': 'Product Two',
            'country_availability': 'selected',
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_2.id,
                }),
            ],
        })

        self.assertEqual(
            product_1.country_selection_ids.mapped('country_id'),
            self.country_1
        )

        self.assertEqual(
            product_2.country_selection_ids.mapped('country_id'),
            self.country_2
        )

    def test_update_country_availability(self):
        """Check updating country availability."""

        product = self.ProductTemplate.create({
            'name': 'Update Availability Product',
        })

        self.assertEqual(product.country_availability, 'all')

        product.country_availability = 'selected'

        self.assertEqual(product.country_availability, 'selected')

    def test_update_country_selection(self):
        """Check adding another country to an existing product."""

        product = self.ProductTemplate.create({
            'name': 'Update Country Product',
            'country_availability': 'selected',
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_1.id,
                }),
            ],
        })

        product.write({
            'country_selection_ids': [
                (0, 0, {
                    'country_id': self.country_2.id,
                }),
            ],
        })

        self.assertEqual(len(product.country_selection_ids), 2)
