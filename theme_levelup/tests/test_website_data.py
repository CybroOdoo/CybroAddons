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
"""Tests for data records, view inheritance and the manifest."""
from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged

from .common import INHERITED_VIEWS, MODULE, PAGE_TEMPLATES, module_file_exists


@tagged("post_install", "-at_install", "theme_levelup")
class TestLevelupData(TransactionCase):

    def test_01_menu_records(self):
        expected = {
            "theme_levelup.menu_about": ("About", "/about", 30),
            "theme_levelup.menu_portfolio": ("Portfolio", "/portfolio", 35),
            "theme_levelup.menu_service": ("Service", "/service", 40),
            "theme_levelup.menu_team": ("Team", "/team", 45),
        }
        main_menu = self.env.ref("website.main_menu")
        for xmlid, (name, url, seq) in expected.items():
            with self.subTest(xmlid=xmlid):
                menu = self.env.ref(xmlid)
                self.assertEqual(menu.name, name)
                self.assertEqual(menu.url, url)
                self.assertEqual(menu.sequence, seq)
                self.assertEqual(menu.parent_id, main_menu)

    def test_02_menus_copied_to_each_website(self):
        for website in self.env["website"].search([]):
            urls = website.menu_id.child_id.mapped("url")
            for url in PAGE_TEMPLATES.values():
                with self.subTest(website=website.name, url=url):
                    self.assertIn(url, urls)

    def test_03_page_templates_exist(self):
        for xmlid in PAGE_TEMPLATES:
            with self.subTest(xmlid=xmlid):
                view = self.env.ref(xmlid)
                self.assertEqual(view.type, "qweb")

    def test_04_inherited_views(self):
        for xmlid, parent in INHERITED_VIEWS.items():
            with self.subTest(xmlid=xmlid):
                view = self.env.ref(xmlid)
                self.assertEqual(view.inherit_id, self.env.ref(parent))
                self.assertTrue(view.active)

    def test_05_combined_archs_valid(self):
        """Every inherited parent must still compile after our xpaths."""
        for parent in set(INHERITED_VIEWS.values()):
            with self.subTest(parent=parent):
                self.assertTrue(self.env.ref(parent).get_combined_arch())

    def test_06_manifest(self):
        manifest = get_manifest(MODULE)
        self.assertTrue(manifest["version"].startswith("20.0."))
        self.assertEqual(manifest["license"], "LGPL-3")
        for dep in ("website", "website_blog", "website_sale"):
            self.assertIn(dep, manifest["depends"])

    def test_07_manifest_assets_exist(self):
        manifest = get_manifest(MODULE)
        for bundle, files in manifest["assets"].items():
            for path in files:
                if isinstance(path, (list, tuple)):
                    path = path[-1]
                with self.subTest(bundle=bundle, path=path):
                    self.assertTrue(module_file_exists(path), f"Missing {path}")

    def test_08_manifest_images_exist(self):
        manifest = get_manifest(MODULE)
        for img in manifest.get("images", []):
            with self.subTest(img=img):
                self.assertTrue(module_file_exists(f"{MODULE}/{img}"))

    def test_09_module_installed(self):
        module = self.env["ir.module.module"].search([("name", "=", MODULE)])
        self.assertEqual(module.state, "installed")
