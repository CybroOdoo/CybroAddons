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

"""Check Avovolt website pages, menus, and lead intake."""

from odoo.addons.theme_avovolt.controllers.lead import create_lead_from_values
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAvovoltWebsite(TransactionCase):
    """Validate the theme's published pages and navigation."""

    def test_website_menu_entries(self):
        """Check Avovolt menu labels, routes, ordering, and parent menus."""
        expected_menus = {
            "theme_avovolt.menu_about": (
                "About Us", "/about-us", "theme_avovolt.avovolt_about_page", 20
            ),
            "theme_avovolt.menu_technology": (
                "Technology", "/technology", "theme_avovolt.avovolt_technology_page", 30
            ),
            "theme_avovolt.menu_membership": (
                "Membership", "/membership", "theme_avovolt.avovolt_membership_page", 40
            ),
            "theme_avovolt.menu_locations": (
                "Locations", "/locations", "theme_avovolt.avovolt_locations_page", 50
            ),
        }
        main_menu = self.env.ref("website.main_menu")

        for xmlid, (name, url, page_xmlid, sequence) in expected_menus.items():
            with self.subTest(xmlid=xmlid):
                menu = self.env.ref(xmlid)
                self.assertEqual(menu.name, name)
                self.assertEqual(menu.url, url)
                self.assertEqual(menu.sequence, sequence)
                self.assertEqual(menu.parent_id, main_menu)
                self.assertEqual(menu.page_id, self.env.ref(page_xmlid))

    def test_published_pages_and_locations_map(self):
        """Ensure theme routes exist and the locations page contains its map."""
        routes = {
            "avovolt_about_page": "/about-us",
            "avovolt_technology_page": "/technology",
            "avovolt_membership_page": "/membership",
            "avovolt_locations_page": "/locations",
        }
        for xmlid, route in routes.items():
            with self.subTest(xmlid=xmlid):
                page = self.env.ref(f"theme_avovolt.{xmlid}")
                self.assertEqual(page.url, route)
                self.assertTrue(page.is_published)

        locations_page = self.env.ref("theme_avovolt.avovolt_locations_page")
        self.assertIn('class="oe_structure avovolt-locations-page"', locations_page.arch)
        self.assertIn('id="lxSvg"', locations_page.arch)

    def test_contact_page_uses_avovolt_styling_and_website_form(self):
        """Keep the standard contact route while applying the theme layout."""
        contact_page = self.env.ref("website.contactus_page")
        contact_view = self.env.ref("theme_avovolt.avovolt_contact_page")

        self.assertEqual(contact_page.url, "/contactus")
        self.assertEqual(contact_view.inherit_id, self.env.ref("website.contactus"))
        self.assertIn("av-contact-page", contact_view.arch)
        self.assertIn('id="contactus_form"', contact_view.arch)
        self.assertIn('action="/website/form/"', contact_view.arch)

    def test_theme_unload_removes_avovolt_pages_and_menus(self):
        """Studio theme unload should remove Avovolt's website records."""
        theme = self.env["ir.module.module"].search(
            [("name", "=", "theme_avovolt")], limit=1
        )
        website = self.env["website"].search([], limit=1)

        theme._theme_unload(website)  # pylint: disable=protected-access

        pages = self.env["website.page"].with_context(active_test=False).search(
            [("key", "=like", "theme_avovolt.%")]
        )
        self.assertFalse(pages)
        menus = self.env["website.menu"].search(
            [
                ("name", "in", ["About Us", "Technology", "Membership", "Locations"]),
                ("url", "in", ["/about-us", "/technology", "/membership", "/locations"]),
            ]
        )
        self.assertFalse(menus)


@tagged("post_install", "-at_install")
class TestAvovoltLeadIntake(HttpCase):
    """Ensure confirmed booking and membership requests are stored in CRM."""

    def _find_lead(self, domain):
        """Read the website-created lead from the shared test transaction."""
        self.env.invalidate_all()
        leads = self.env["crm.lead"].sudo().with_context(active_test=False).search_read(
            domain,
            ["contact_name", "phone", "email_from", "description"],
            limit=1,
        )
        return leads[0] if leads else None

    def _create_lead(self, values):
        """Run the lead logic in the test transaction (no HTTP hop)."""
        return create_lead_from_values(self.env, values)

    def _submit_lead(self, values):
        """Submit lead values through the public website endpoint."""
        response = self.url_open(
            "/avovolt/lead",
            json={
                "jsonrpc": "2.0",
                "method": "call",
                "params": {"values": values},
                "id": 1,
            },
            headers={"X-Odoo-Database": self.env.cr.dbname},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["result"]

    def test_booking_request_creates_detailed_lead(self):
        """Keep booking selection and contact details on the CRM lead."""
        result = self._create_lead({
            "kind": "booking",
            "name": "Aarav Sharma",
            "phone": "9876543210",
            "email": "aarav@example.com",
            "vehicle": "Tata Nexon EV",
            "reference": "AVB-ABC234",
            "station": "AvoVolt Central",
            "station_id": "AV-BLR-01",
            "city": "Bengaluru",
            "area": "Indiranagar",
            "pin": "560038",
            "arrival": "2030-06-15",
            "time": "10:30",
            "duration": "60",
            "connector": "CCS2",
            "connector_kind": "DC Fast",
            "connector_kw": "150",
            "estimated_kwh": "63.681818",
            "energy_rate": "11",
            "booking_fee": "49",
            "estimated_total": "749.5",
        })

        self.assertTrue(result["success"])
        lead = self._find_lead([("name", "like", "AVB-ABC234")])
        self.assertTrue(lead)
        self.assertEqual(lead["contact_name"], "Aarav Sharma")
        self.assertEqual(lead["phone"], "9876543210")
        self.assertEqual(lead["email_from"], "aarav@example.com")
        self.assertIn("Arrival: 2030-06-15 at 10:30", lead["description"])
        self.assertIn("Connector: CCS2 · DC Fast · 150 kW", lead["description"])
        self.assertIn("Booking fee: ₹49.00", lead["description"])
        self.assertIn("Vehicle: Tata Nexon EV", lead["description"])

    def test_membership_request_creates_detailed_lead(self):
        """Keep the selected plan, billing period, and contact on the lead."""
        result = self._create_lead({
            "kind": "membership",
            "name": "Meera Iyer",
            "phone": "9876543211",
            "email": "meera@example.com",
            "vehicle": "Hyundai Ioniq 5",
            "plan": "prime",
            "billing": "Yearly",
        })

        self.assertTrue(result["success"])
        lead = self._find_lead([
            ("name", "=", "AvoVolt membership request · Avolt Prime"),
            ("email_from", "=", "meera@example.com"),
        ])
        self.assertTrue(lead)
        self.assertIn("Billing: Yearly", lead["description"])
        self.assertIn("Membership fee: ₹12990.00", lead["description"])
        self.assertIn("Vehicle: Hyundai Ioniq 5", lead["description"])

    def test_invalid_request_does_not_create_lead(self):
        """Reject unsupported membership plans before creating a CRM lead."""
        result = self._create_lead({
            "kind": "membership",
            "name": "Invalid Plan",
            "phone": "9876543212",
            "email": "invalid-plan@example.com",
            "plan": "premium-extra",
            "billing": "Monthly",
        })

        self.assertFalse(result["success"])
        self.assertFalse(
            self._find_lead([("email_from", "=", "invalid-plan@example.com")])
        )

    def test_lead_route_is_reachable_by_public_users(self):
        """Smoke-test the public JSON route; the lead itself is checked above."""
        result = self._submit_lead({
            "kind": "membership",
            "name": "Route Check",
            "phone": "9876543213",
            "email": "route-check@example.com",
            "plan": "essential",
            "billing": "Monthly",
        })
        self.assertTrue(result["success"])