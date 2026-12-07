# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.tests import tagged

from .common import LegoHttpCase


@tagged('post_install', '-at_install')
class TestLegoPages(LegoHttpCase):
    """ Smoke tests: pages render without template errors once the theme is applied. """

    def setUp(self):
        super().setUp()
        self._apply_theme()

    def test_pages_render(self):
        for path in ('/', '/shop', '/shop/cart', '/contactus', '/web/login'):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200, path)
                self.assertNotIn('Template fallback', response.text, path)

    def test_lego_header(self):
        response = self.url_open('/')
        self.assertIn('navbar-brand', response.text)
        self.assertIn('LEGO', response.text)

    def test_footer_newsletter_form(self):
        response = self.url_open('/')
        self.assertIn('subscribe-btn', response.text)
