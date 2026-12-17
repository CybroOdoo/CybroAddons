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
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWebsite(TransactionCase):
    """Test cases for website model customizations."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        if not cls.website:
            cls.website = cls.env['website'].create({
                'name': 'Test Website',
            })

    def test_website_fields_defaults(self):
        """Test default values of custom fields on website."""
        new_website = self.env['website'].create({
            'name': 'New Test Website',
        })
        self.assertFalse(new_website.mobile_number)
        self.assertFalse(new_website.company)
        self.assertFalse(new_website.address)
        self.assertFalse(new_website.phone)
        self.assertFalse(new_website.mobile)
        self.assertFalse(new_website.email)
        self.assertFalse(new_website.website)
        self.assertFalse(new_website.vat)
        self.assertFalse(new_website.address_in_online)
        self.assertFalse(new_website.hide_marker_icons)
        self.assertFalse(new_website.show_phone_icon)
        self.assertFalse(new_website.country_flag)
        self.assertFalse(new_website.facebook)
        self.assertFalse(new_website.twitter)
        self.assertFalse(new_website.linked_in)
        self.assertFalse(new_website.instagram)
        self.assertFalse(new_website.git_hub)

    def test_website_fields_update(self):
        """Test updating custom fields on website."""
        self.website.write({
            'mobile_number': '+1234567890',
            'company': True,
            'address': True,
            'phone': True,
            'mobile': True,
            'email': True,
            'website': True,
            'vat': True,
            'address_in_online': True,
            'hide_marker_icons': True,
            'show_phone_icon': True,
            'country_flag': True,
            'facebook': True,
            'twitter': True,
            'linked_in': True,
            'instagram': True,
            'git_hub': True,
            'social_facebook': 'https://facebook.com/cybrosys',
            'social_twitter': 'https://twitter.com/cybrosys',
            'social_linked_in': 'https://linkedin.com/company/cybrosys',
            'social_instagram': 'https://instagram.com/cybrosys',
            'social_git_hub': 'https://github.com/cybrosys',
        })

        self.assertEqual(self.website.mobile_number, '+1234567890')
        self.assertTrue(self.website.company)
        self.assertTrue(self.website.address)
        self.assertTrue(self.website.phone)
        self.assertTrue(self.website.mobile)
        self.assertTrue(self.website.email)
        self.assertTrue(self.website.website)
        self.assertTrue(self.website.vat)
        self.assertTrue(self.website.address_in_online)
        self.assertTrue(self.website.hide_marker_icons)
        self.assertTrue(self.website.show_phone_icon)
        self.assertTrue(self.website.country_flag)
        self.assertTrue(self.website.facebook)
        self.assertTrue(self.website.twitter)
        self.assertTrue(self.website.linked_in)
        self.assertTrue(self.website.instagram)
        self.assertTrue(self.website.git_hub)
        self.assertEqual(self.website.social_facebook, 'https://facebook.com/cybrosys')
        self.assertEqual(self.website.social_twitter, 'https://twitter.com/cybrosys')
        self.assertEqual(self.website.social_linked_in, 'https://linkedin.com/company/cybrosys')
        self.assertEqual(self.website.social_instagram, 'https://instagram.com/cybrosys')
        self.assertEqual(self.website.social_git_hub, 'https://github.com/cybrosys')
