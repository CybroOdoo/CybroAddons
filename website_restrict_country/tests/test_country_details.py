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
from odoo.tests import tagged
from odoo.tests.common import TransactionCase



@tagged('post_install', '-at_install')
class TestCountryDetails(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        Country = cls.env['res.country']

        # Reuse existing country or create a new one
        cls.country = Country.search(
            [('code', '=', 'TC')],
            limit=1
        )

        if not cls.country:
            cls.country = Country.create({
                'name': 'Test Country',
                'code': 'TC',
            })

        cls.country_2 = Country.search(
            [('code', '=', 'AT')],
            limit=1
        )

        if not cls.country_2:
            cls.country_2 = Country.create({
                'name': 'Another Test Country',
                'code': 'AT',
            })

        cls.product = cls.env['product.template'].create({
            'name': 'Test Product',
        })

    def test_country_details_creation(self):
        """Test country details record creation."""

        country_details = self.env['country.details'].create({
            'country_id': self.country.id,
            'product_tmpl_id': self.product.id,
        })

        self.assertTrue(country_details.id)
        self.assertEqual(country_details.country_id, self.country)
        self.assertEqual(country_details.product_tmpl_id, self.product)

    def test_country_code_related_field(self):
        """Test related country code field."""

        country_details = self.env['country.details'].create({
            'country_id': self.country.id,
        })

        self.assertEqual(
            country_details.country_code,
            self.country.code
        )

    def test_country_code_update(self):
        """Test whether country code updates automatically."""

        country_details = self.env['country.details'].create({
            'country_id': self.country.id,
        })

        # Avoid changing a shared country code.
        country = self.env['res.country'].create({
            'name': 'Temporary Country',
            'code': 'ZZ',
        })

        country_details.country_id = country

        self.assertEqual(
            country_details.country_code,
            country.code
        )

    def test_country_required_field(self):
        """Test that country_id is mandatory."""

        from psycopg2 import IntegrityError

        with self.assertRaises(IntegrityError):
            with self.cr.savepoint():
                self.env['country.details'].create({
                    'product_tmpl_id': self.product.id,
                })

    def test_country_details_without_product(self):
        """Test creating country details without a product."""

        country_details = self.env['country.details'].create({
            'country_id': self.country.id,
        })

        self.assertTrue(country_details.id)
        self.assertFalse(country_details.product_tmpl_id)

    def test_multiple_country_details(self):
        """Test creating multiple country details records."""

        record_1 = self.env['country.details'].create({
            'country_id': self.country.id,
            'product_tmpl_id': self.product.id,
        })

        record_2 = self.env['country.details'].create({
            'country_id': self.country_2.id,
            'product_tmpl_id': self.product.id,
        })

        self.assertNotEqual(
            record_1.country_id,
            record_2.country_id
        )

        self.assertEqual(
            record_1.product_tmpl_id,
            record_2.product_tmpl_id
        )
