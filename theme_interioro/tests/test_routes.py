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
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestInterioroRoutes(HttpCase):
    """Public catalogue pages render and unpublished records are hidden."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env['website'].search([], limit=1)
        cls.env['ir.module.module'].search(
            [('name', '=', 'theme_interioro')])._theme_load(website)
        cls.product = cls.env['interioro.product'].create(
            {'name': 'Test Product', 'description': '<p>Hello</p>'})
        cls.hidden = cls.env['interioro.product'].create(
            {'name': 'Hidden Product', 'is_published': False})
        cls.service = cls.env['interioro.service'].create(
            {'name': 'Test Service'})

    def test_slug_is_generated(self):
        self.assertEqual(self.product.slug, 'test-product')

    def test_public_lists(self):
        for url in ('/about', '/products', '/services'):
            self.assertEqual(self.url_open(url).status_code, 200, url)

    def test_detail_pages(self):
        self.assertEqual(self.url_open('/products/test-product').status_code, 200)
        self.assertEqual(self.url_open('/services/test-service').status_code, 200)

    def test_unpublished_is_not_found(self):
        self.assertEqual(self.url_open('/products/hidden-product').status_code, 404)

    def test_toggle_is_published(self):
        self.assertTrue(self.product.is_published)
        self.product.toggle_is_published()
        self.assertFalse(self.product.is_published)
        self.product.toggle_is_published()
        self.assertTrue(self.product.is_published)
