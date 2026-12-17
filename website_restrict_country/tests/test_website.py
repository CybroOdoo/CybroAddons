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
class TestWebsite(TransactionCase):
    """Test cases for website country configuration."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.Website = cls.env['website']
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
                'name': 'Test Country IN',
                'code': 'IN',
            })

        if not cls.country_2:
            cls.country_2 = cls.Country.create({
                'name': 'Test Country US',
                'code': 'US',
            })

    # ---------------------------------------------------------
    # Helper method
    # ---------------------------------------------------------

    def _create_website(self, name='Test Website', countries=None,
                        default_country=None, cart_message=None):
        """Helper method to create a website."""

        if countries is None:
            countries = self.country_1 | self.country_2

        if default_country is None:
            default_country = self.country_1

        # Accept both recordsets and Python lists.
        country_ids = (
            countries.ids
            if hasattr(countries, 'ids')
            else [country.id for country in countries]
        )

        return self.Website.create({
            'name': name,
            'country_ids': [(6, 0, country_ids)],
            'default_country_id': default_country.id,
            'cart_message': cart_message,
        })

    # ---------------------------------------------------------
    # Website creation tests
    # ---------------------------------------------------------

    def test_website_creation(self):
        """Test website creation with country configuration."""

        website = self._create_website()

        self.assertTrue(website.id)

        self.assertEqual(
            website.country_ids,
            self.country_1 | self.country_2
        )

        self.assertEqual(
            website.default_country_id,
            self.country_1
        )

    def test_website_country_ids(self):
        """Test Many2many country relationship."""

        website = self._create_website(
            countries=self.country_1
        )

        self.assertEqual(
            website.country_ids,
            self.country_1
        )

        self.assertIn(
            self.country_1,
            website.country_ids
        )

    def test_website_default_country(self):
        """Test default country configuration."""

        website = self._create_website(
            default_country=self.country_2
        )

        self.assertEqual(
            website.default_country_id,
            self.country_2
        )

    # ---------------------------------------------------------
    # Country update tests
    # ---------------------------------------------------------

    def test_update_default_country(self):
        """Test updating website default country."""

        website = self._create_website()

        website.write({
            'default_country_id': self.country_2.id,
        })

        self.assertEqual(
            website.default_country_id,
            self.country_2
        )

    def test_update_country_ids(self):
        """Test updating available countries."""

        website = self._create_website()

        website.write({
            'country_ids': [(6, 0, [self.country_2.id])],
        })

        self.assertEqual(
            website.country_ids,
            self.country_2
        )

        self.assertNotIn(
            self.country_1,
            website.country_ids
        )

    def test_add_country_to_website(self):
        """Test adding a country to an existing website."""

        website = self._create_website(
            countries=self.country_1
        )

        website.write({
            'country_ids': [(4, self.country_2.id)],
        })

        self.assertIn(
            self.country_1,
            website.country_ids
        )

        self.assertIn(
            self.country_2,
            website.country_ids
        )

    # ---------------------------------------------------------
    # Cart message tests
    # ---------------------------------------------------------

    def test_website_cart_message(self):
        """Test setting custom cart message."""

        message = (
            'Some products are unavailable in your country.'
        )

        website = self._create_website(
            cart_message=message
        )

        self.assertEqual(
            website.cart_message,
            message
        )

    def test_update_cart_message(self):
        """Test updating cart message."""

        website = self._create_website(
            cart_message='Old message'
        )

        website.write({
            'cart_message': 'Updated cart message',
        })

        self.assertEqual(
            website.cart_message,
            'Updated cart message'
        )

    def test_empty_cart_message(self):
        """Test website with empty cart message."""

        website = self._create_website(
            cart_message=False
        )

        self.assertFalse(
            website.cart_message
        )

    # ---------------------------------------------------------
    # Multiple website tests
    # ---------------------------------------------------------

    def test_multiple_websites_country_configuration(self):
        """Test independent country configurations."""

        website_1 = self._create_website(
            name='Website One',
            countries=self.country_1,
            default_country=self.country_1,
        )

        website_2 = self._create_website(
            name='Website Two',
            countries=self.country_2,
            default_country=self.country_2,
        )

        self.assertEqual(
            website_1.country_ids,
            self.country_1
        )

        self.assertEqual(
            website_2.country_ids,
            self.country_2
        )

        self.assertEqual(
            website_1.default_country_id,
            self.country_1
        )

        self.assertEqual(
            website_2.default_country_id,
            self.country_2
        )

    # ---------------------------------------------------------
    # Required field tests
    # ---------------------------------------------------------

    def test_website_country_ids_required(self):
        """Test website country_ids field behavior."""

        website = self._create_website(
            countries=self.country_1
        )

        website.write({
            'country_ids': [(5, 0, 0)],
        })

        # Many2many required=True does not enforce a database
        # NOT NULL constraint on the relation table.
        self.assertFalse(website.country_ids)

    def test_selected_country_defaults_to_website_country(self):
        """Without a visitor selection the default country is used."""

        website = self._create_website()

        self.assertEqual(
            website._get_restrict_country(),
            website.default_country_id,
            "The website default country should be used.",
        )
