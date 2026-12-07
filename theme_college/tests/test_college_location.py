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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestCollegeLocation(HttpCase):
    """Tests the college location model and the theme website pages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        website = cls.env['website'].search([], limit=1)
        cls.env['ir.module.module'].search(
            [('name', '=', 'theme_college')])._theme_load(website)
        cls.location = cls.env['college.location'].create({
            'country_id': cls.env.ref('base.in').id,
            'description': 'Small description',
            'image': 'R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==',
            'location': 'Kochi',
            'phone': '+91 1234567890',
            'email': 'college@example.com',
            'about_us': 'About the college',
        })

    def test_location_record(self):
        """The record is created and named after its country."""
        self.assertEqual(self.location.display_name, 'India')

    def test_theme_pages(self):
        """The custom pages and the location detail page are reachable."""
        for url in ('/college_alumni', '/college_course',
                    '/college_facility', '/college_gallery',
                    f'/college_location/{self.location.id}'):
            with self.subTest(url=url):
                self.assertEqual(self.url_open(url).status_code, 200)

    def test_location_page_content(self):
        """The location page shows the details of the record."""
        page = self.url_open(f'/college_location/{self.location.id}').text
        self.assertIn('Kochi', page)
        self.assertIn('About the college', page)

    def test_contact_form(self):
        """The contact page uses the standard website form submit button."""
        page = self.url_open('/contactus').text
        self.assertIn('s_website_form_send', page)

    def test_footer(self):
        """The custom footer is rendered."""
        self.assertIn('Quick Links', self.url_open('/college_course').text)

    def test_get_college_locations(self):
        """The JSON route returns the markup of the locations."""
        response = self.make_jsonrpc_request('/get_college_locations', {})
        self.assertIn('India', response)

    def test_get_college_locations_empty(self):
        """The JSON route returns a message when there is no location."""
        self.env['college.location'].search([]).unlink()
        response = self.make_jsonrpc_request('/get_college_locations', {})
        self.assertIn('Please add college location', response)
