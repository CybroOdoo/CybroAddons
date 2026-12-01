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
from odoo.tests import common, tagged


@tagged('post_install', '-at_install')
class TestLumieeEventsMenuAndPages(common.TransactionCase):
    """Test suite for Lumiee Events website menus and website.page records."""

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

    def test_01_website_menu_records_exist(self):
        """Verify that the theme's custom website menus exist with proper names and URLs."""
        menu_checks = {
            'theme_lumiee_events.menu_services': ('Services', '/services', 20),
            'theme_lumiee_events.menu_gallery': ('Gallery', '/gallery', 30),
            'theme_lumiee_events.menu_pricing': ('Pricing', '/pricing', 40),
            'theme_lumiee_events.menu_contact': ('Contact', '/contact', 50),
        }
        main_menu = self.env.ref('website.main_menu')
        for xml_id, (expected_name, expected_url, expected_seq) in menu_checks.items():
            menu = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(menu, f"Menu record '{xml_id}' must exist.")
            self.assertEqual(menu.name, expected_name, f"Menu name for '{xml_id}' should match.")
            self.assertEqual(menu.url, expected_url, f"Menu URL for '{xml_id}' should match.")
            self.assertEqual(menu.sequence, expected_seq, f"Menu sequence for '{xml_id}' should match.")
            self.assertEqual(menu.parent_id, main_menu, f"Menu parent for '{xml_id}' must be main_menu.")

    def test_02_menu_ordering(self):
        """Verify that menus are sequenced in the expected display order."""
        menu_services = self.env.ref('theme_lumiee_events.menu_services')
        menu_gallery = self.env.ref('theme_lumiee_events.menu_gallery')
        menu_pricing = self.env.ref('theme_lumiee_events.menu_pricing')
        menu_contact = self.env.ref('theme_lumiee_events.menu_contact')

        self.assertLess(menu_services.sequence, menu_gallery.sequence)
        self.assertLess(menu_gallery.sequence, menu_pricing.sequence)
        self.assertLess(menu_pricing.sequence, menu_contact.sequence)

    def test_03_website_page_records(self):
        """Ensure website.page records are correctly configured and published."""
        pages_to_check = [
            ('theme_lumiee_events.le_services_page_page', 'Services', '/services'),
            ('theme_lumiee_events.le_gallery_page_page', 'Gallery', '/gallery'),
            ('theme_lumiee_events.le_pricing_page_page', 'Pricing', '/pricing'),
            ('theme_lumiee_events.le_contact_page_page', 'Contact', '/contact'),
        ]
        for xml_id, expected_name, expected_url in pages_to_check:
            page = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(page, f"Website page '{xml_id}' must exist.")
            self.assertEqual(page.name, expected_name, f"Page name for '{xml_id}' should match.")
            self.assertEqual(page.url, expected_url, f"Page url for '{xml_id}' should match.")
            self.assertTrue(page.is_published, f"Page '{xml_id}' must be published.")
            self.assertTrue(page.view_id, f"Page '{xml_id}' must have an associated view_id.")

    def test_04_default_contactus_menu_removed(self):
        """Verify that default Odoo contactus menus were removed as defined in website_menu_data.xml."""
        stale_menus = self.env['website.menu'].search([
            ('url', 'in', ['/contactus', '/contact-us']),
            ('website_id', 'in', [False, self.website.id]),
        ])
        self.assertFalse(stale_menus, "Stale default /contactus menus should be removed.")
