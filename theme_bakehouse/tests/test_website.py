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
"""Check Bake House pages, menus, orders, and CRM lead intake."""

# pylint: disable=import-error,no-name-in-module
from odoo.addons.theme_bakehouse.controllers.main import create_order_and_lead
from odoo.http import Request
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestBakehouseWebsite(TransactionCase):
    """Validate the theme's published pages and navigation."""

    def test_website_menu_entries(self):
        """Check Bake House menu names, URLs, sequences, and linked pages."""
        expected_menus = {
            "theme_bakehouse.menu_menu": (
                "Menu", "/menu", "theme_bakehouse.page_menu_page", 20,
            ),
            "theme_bakehouse.menu_story": (
                "Our Story", "/our-story", "theme_bakehouse.page_story_page", 30,
            ),
            "theme_bakehouse.menu_specialties": (
                "Specialties", "/specialties", "theme_bakehouse.page_specialties_page", 40,
            ),
            "theme_bakehouse.menu_order": (
                "Order", "/order", "theme_bakehouse.page_order_page", 60,
            ),
        }
        for xmlid, (name, url, page_xmlid, sequence) in expected_menus.items():
            with self.subTest(xmlid=xmlid):
                menu = self.env.ref(xmlid)
                self.assertEqual(menu.name, name)
                self.assertEqual(menu.url, url)
                self.assertEqual(menu.sequence, sequence)
                self.assertEqual(menu.page_id, self.env.ref(page_xmlid))

        contact_menu = self.env.ref("theme_bakehouse.menu_contact")
        self.assertEqual(contact_menu.name, "Contact")
        self.assertEqual(contact_menu.url, "/contactus")
        self.assertEqual(contact_menu.sequence, 50)

    def test_published_pages_and_order_form(self):
        """Ensure the theme pages are published and the order form uses its route."""
        pages = {
            "page_menu_page": "/menu",
            "page_story_page": "/our-story",
            "page_specialties_page": "/specialties",
            "page_order_page": "/order",
        }
        for xmlid, route in pages.items():
            with self.subTest(xmlid=xmlid):
                page = self.env.ref(f"theme_bakehouse.{xmlid}")
                self.assertEqual(page.url, route)
                self.assertTrue(page.is_published)

        order_view = self.env.ref("theme_bakehouse.page_order")
        self.assertIn("s_bakehouse_order_wizard", order_view.arch)
        self.assertIn('class="js-order-form"', order_view.arch)
        self.assertIn('name="date"', order_view.arch)

    def test_contact_page_uses_bakehouse_layout(self):
        """Keep the standard contact route while applying the theme content."""
        contact_page = self.env.ref("website.contactus_page")
        contact_view = self.env.ref("theme_bakehouse.contactus")

        self.assertEqual(contact_page.url, "/contactus")
        self.assertEqual(contact_view.inherit_id, self.env.ref("website.contactus"))
        self.assertIn("contact-hero", contact_view.arch)
        self.assertIn("s_bakehouse_visit", contact_view.arch)

    def test_theme_unload_removes_bakehouse_pages_and_menus(self):
        """Studio theme unload should remove Bake House website records."""
        theme = self.env["ir.module.module"].search(
            [("name", "=", "theme_bakehouse")], limit=1
        )
        website = self.env["website"].search([], limit=1)

        theme._theme_unload(website)  # pylint: disable=protected-access

        pages = self.env["website.page"].with_context(active_test=False).search(
            [("key", "=like", "theme_bakehouse.%")]
        )
        self.assertFalse(pages)
        menus = self.env["website.menu"].search([
            ("name", "in", ["Menu", "Our Story", "Specialties", "Contact", "Order"]),
            ("url", "in", ["/menu", "/our-story", "/specialties", "/contactus", "/order"]),
        ])
        self.assertFalse(menus)


@tagged("post_install", "-at_install")
class TestBakehouseOrderIntake(TransactionCase):
    """Check website order submissions and their linked CRM leads."""

    def _create_order(self, values):
        """Run the order and lead creation logic in the test transaction."""
        return create_order_and_lead(self.env, values)

    def _find_lead(self, domain):
        """Read an order lead, including leads outside the test user's rules."""
        self.env.invalidate_all()
        leads = self.env["crm.lead"].sudo().with_context(active_test=False).search_read(
            domain,
            ["contact_name", "phone", "email_from", "description"],
            limit=1,
        )
        return leads[0] if leads else None

    def test_order_submission_creates_detailed_order_and_lead(self):
        """Keep order selection, schedule, dietary notes, and contact on CRM."""
        result = self._create_order({
            "type": "Celebration Cake",
            "date": "2030-06-15",
            "time": "10:30",
            "qty": "12",
            "message": "Vanilla cake with strawberry filling",
            "dietary_notes": "Gluten-free",
            "name": "Aarav Sharma",
            "email": "aarav.bakehouse@example.com",
            "phone": "+1 555 010 2020",
        })

        self.assertEqual(result["status"], "success")
        order = self.env["bakehouse.order"].sudo().browse(result["order_id"])
        self.assertTrue(order.exists())
        self.assertEqual(order.name, result["order_ref"])
        self.assertEqual(order.occasion, "cake")
        self.assertEqual(order.pickup_date.isoformat(), "2030-06-15")
        self.assertEqual(order.quantity, 12)
        self.assertIn("Pickup time: 10:30", order.description)
        self.assertIn("Dietary notes: Gluten-free", order.description)
        self.assertTrue(order.lead_id)

        lead = self._find_lead([("id", "=", order.lead_id.id)])
        self.assertTrue(lead)
        self.assertEqual(lead["contact_name"], "Aarav Sharma")
        self.assertEqual(lead["phone"], "+1 555 010 2020")
        self.assertEqual(lead["email_from"], "aarav.bakehouse@example.com")
        self.assertIn(result["order_ref"], lead["description"])
        self.assertIn("Celebration Cake", lead["description"])
        self.assertIn("Vanilla cake with strawberry filling", lead["description"])
        self.assertIn("Pickup time: 10:30", lead["description"])
        self.assertIn("Dietary notes: Gluten-free", lead["description"])

    def test_invalid_order_does_not_create_order_or_lead(self):
        """Reject past pickup dates without storing an order or CRM lead."""
        email = "invalid.bakehouse@example.com"
        result = self._create_order({
            "type": "Everyday Pickup",
            "date": "2020-01-01",
            "qty": "1",
            "message": "One sourdough loaf",
            "name": "Invalid Date",
            "email": email,
        })

        self.assertEqual(result["status"], "error")
        self.assertFalse(self.env["bakehouse.order"].sudo().search([
            ("email", "=", email),
        ]))
        self.assertFalse(self._find_lead([("email_from", "=", email)]))


@tagged("post_install", "-at_install")
class TestBakehouseOrderRoute(HttpCase):  # pylint: disable=too-few-public-methods
    """Smoke-test public access to the order submission endpoint."""

    def test_order_route_accepts_a_valid_request(self):
        """Confirm a valid website request reaches the order handler."""
        self.authenticate(None, None)
        csrf_token = Request.csrf_token(self)

        response = self.url_open(
            "/bakehouse/order/submit",
            json={
                "jsonrpc": "2.0",
                "method": "call",
                "params": {
                    "csrf_token": csrf_token,
                    "type": "Everyday Pickup",
                    "date": "2030-06-15",
                    "qty": "2",
                    "message": "Two country loaves",
                    "name": "Route Check",
                    "email": "route-check@example.com",
                    "phone": "+1 555 010 2021",
                },
                "id": 1,
            },
            headers={"X-Odoo-Database": self.env.cr.dbname},
        )
        self.assertEqual(response.status_code, 200, response.text)
        response_data = response.json()
        self.assertIn("result", response_data, response.text)
        self.assertEqual(response_data["result"]["status"], "success")
