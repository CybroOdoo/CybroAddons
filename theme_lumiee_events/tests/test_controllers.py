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
from odoo.addons.website.tools import MockRequest
from ..controllers.theme_lumiee_events import LumieeEventsWebsite


@tagged('post_install', '-at_install')
class TestLumieeEventsControllers(HttpCase):
    """Test suite for Lumiee Events HTTP controllers and frontend routes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()
        cls.theme = cls.env['ir.module.module'].search([('name', '=', 'theme_lumiee_events')])
        if cls.website.theme_id != cls.theme:
            cls.website.theme_id = cls.theme.id
            cls.theme._theme_load(cls.website)
            cls.env.flush_all()

    def setUp(self):
        super().setUp()
        self.website = self.env['website'].get_current_website()
        self.controller = LumieeEventsWebsite()

    def test_01_public_services_route(self):
        """Test public HTTP GET request to /services endpoint."""
        response = self.url_open('/services')
        self.assertEqual(response.status_code, 200, "Services page should return 200 OK")
        self.assertIn("Our Services", response.text, "Services page should contain title")
        self.assertIn("Wedding Planning", response.text, "Services page should mention Wedding Planning")
        self.assertIn("Corporate Events", response.text, "Services page should mention Corporate Events")

    def test_02_public_gallery_route(self):
        """Test public HTTP GET request to /gallery endpoint."""
        response = self.url_open('/gallery')
        self.assertEqual(response.status_code, 200, "Gallery page should return 200 OK")
        self.assertIn("Recent Masterpieces", response.text, "Gallery page should contain title")
        self.assertIn("All Events", response.text, "Gallery page should contain filter tabs")

    def test_03_public_pricing_route(self):
        """Test public HTTP GET request to /pricing endpoint."""
        response = self.url_open('/pricing')
        self.assertEqual(response.status_code, 200, "Pricing page should return 200 OK")
        self.assertIn("Transparent Pricing", response.text, "Pricing page should contain title")
        self.assertIn("Day-Of Coordination", response.text, "Pricing page should list Day-Of plan")
        self.assertIn("Full Service Planning", response.text, "Pricing page should list Full Service plan")

    def test_04_public_contact_route(self):
        """Test public HTTP GET request to /contact endpoint."""
        response = self.url_open('/contact')
        self.assertEqual(response.status_code, 200, "Contact page should return 200 OK")
        self.assertIn("Get in Touch", response.text, "Contact page should contain header")
        self.assertIn("Send Us a Message", response.text, "Contact page should contain contact form title")

    def test_05_public_homepage_route(self):
        """Test public HTTP GET request to homepage /."""
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200, "Homepage should return 200 OK")
        self.assertIn("Crafting Unforgettable Experiences", response.text, "Homepage should render theme hero banner")

    def test_06_public_contactus_thank_you_route(self):
        """Test public HTTP GET request to /contactus-thank-you page."""
        response = self.url_open('/contactus-thank-you')
        self.assertEqual(response.status_code, 200, "Thank-you page should return 200 OK")
        self.assertIn("Message Received!", response.text, "Thank-you page should show customized confirmation")
        self.assertIn("Lumiee Events", response.text, "Thank-you page should mention Lumiee Events")

    def test_07_authenticated_user_access(self):
        """Verify that authenticated internal users can access theme pages without errors."""
        self.authenticate('admin', 'admin')
        for url in ['/services', '/gallery', '/pricing', '/contact']:
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200, f"Authenticated user should access {url}")

    def test_08_controller_methods_unit(self):
        """Directly call controller methods in a MockRequest context."""
        with MockRequest(self.env, website=self.website):
            # Test services
            resp_services = self.controller.services()
            self.assertEqual(resp_services.status_code, 200)

            # Test gallery
            resp_gallery = self.controller.gallery()
            self.assertEqual(resp_gallery.status_code, 200)

            # Test pricing
            resp_pricing = self.controller.pricing()
            self.assertEqual(resp_pricing.status_code, 200)

            # Test contact
            resp_contact = self.controller.contact()
            self.assertEqual(resp_contact.status_code, 200)
