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
# pylint: disable=import-error,no-name-in-module

"""Menu and cleanup tests for the Nexa Guard theme."""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestNexaGuardWebsiteMenus(TransactionCase):
    """Check Nexa Guard's website menu records without browser requests."""

    def test_website_menu_entries(self):
        """Check menu labels, URLs, ordering, and parent menus."""
        expected_menus = {
            "theme_nexa_guard.menu_about": ("About Us", "/about-us", 20),
            "theme_nexa_guard.menu_technology": ("Technology", "/technology", 40),
            "theme_nexa_guard.menu_services": ("Services", "/services", 30),
            "theme_nexa_guard.menu_faq": ("FAQ", "/faq", 50),
            "theme_nexa_guard.menu_contact": ("Contact Us", "/contactus", 60),
        }
        main_menu = self.env.ref("website.main_menu")

        for xmlid, (name, url, sequence) in expected_menus.items():
            with self.subTest(xmlid=xmlid):
                menu = self.env.ref(xmlid, raise_if_not_found=False)
                self.assertTrue(menu, f"Missing website menu: {xmlid}")
                self.assertEqual(menu.name, name)
                self.assertEqual(menu.url, url)
                self.assertEqual(menu.sequence, sequence)
                self.assertEqual(menu.parent_id, main_menu)

    def test_published_pages_and_contact_form(self):
        """Confirm the theme pages exist and contact form redirects to its thank-you page."""
        page_routes = {
            "service_about_page": "/about-us",
            "technology_nexa_page": "/technology",
            "service_nexa_page": "/services",
            "faq_nexa_page": "/faq",
            "page_contact_thankyou": "/contact/thank-you",
        }
        for xmlid, route in page_routes.items():
            with self.subTest(xmlid=xmlid):
                page = self.env.ref(f"theme_nexa_guard.{xmlid}")
                self.assertEqual(page.url, route)
                self.assertTrue(page.is_published)

        contact_menu = self.env.ref("theme_nexa_guard.menu_contact")
        self.assertEqual(contact_menu.page_id, self.env.ref("website.contactus_page"))
        contact_view = self.env.ref("theme_nexa_guard.contact_page")
        self.assertIn('data-success-mode="redirect"', contact_view.arch)
        self.assertIn('data-success-page="/contact/thank-you"', contact_view.arch)
        self.assertIn('name="email_to"', contact_view.arch)

    def test_theme_unload_removes_theme_pages_and_menus(self):
        """Studio theme unload must remove Nexa Guard's owned website records."""
        theme = self.env["ir.module.module"].search(
            [("name", "=", "theme_nexa_guard")], limit=1
        )
        website = self.env["website"].search([], limit=1)

        theme._theme_unload(website)  # pylint: disable=protected-access

        pages = self.env["website.page"].with_context(active_test=False).search(
            [("key", "=like", "theme_nexa_guard.%")]
        )
        self.assertFalse(pages)
        menus = self.env["website.menu"].search(
            [
                (
                    "name",
                    "in",
                    ["About Us", "Technology", "Services", "FAQ", "Contact Us"],
                ),
                (
                    "url",
                    "in",
                    ["/about-us", "/technology", "/services", "/faq", "/contactus"],
                ),
            ]
        )
        self.assertFalse(menus)
