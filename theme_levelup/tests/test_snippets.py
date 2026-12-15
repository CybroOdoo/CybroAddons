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
"""Tests for the snippet templates and their registration in the editor."""
import re

from odoo.tests import TransactionCase, tagged

from .common import IMG_SRC_RE, SNIPPET_TEMPLATES, activate_theme, module_file_exists


@tagged("post_install", "-at_install", "theme_levelup")
class TestLevelupSnippets(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = activate_theme(cls.env)
        # Render and read archs as the website the theme is active on.
        cls.env = cls.env(context=dict(cls.env.context, website_id=cls.website.id))

    def _render(self, xmlid):
        html = self.env["ir.qweb"].with_context(website_id=self.website.id)._render(xmlid, {})
        return str(html)

    def _snippets_arch(self):
        return self.env.ref("website.snippets").with_context(
            website_id=self.website.id).get_combined_arch()

    def test_01_all_snippets_exist(self):
        for xmlid in SNIPPET_TEMPLATES:
            with self.subTest(xmlid=xmlid):
                self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False),
                                f"{xmlid} not found")

    def test_02_all_snippets_render(self):
        for xmlid in SNIPPET_TEMPLATES:
            with self.subTest(xmlid=xmlid):
                html = self._render(xmlid)
                self.assertTrue(html.strip().startswith("<section"),
                                f"{xmlid} does not render a root <section>")

    def test_03_snippets_registered_in_editor(self):
        arch = self._snippets_arch()
        for xmlid in SNIPPET_TEMPLATES:
            with self.subTest(xmlid=xmlid):
                self.assertIn(f't-snippet="{xmlid}"', arch,
                              f"{xmlid} is not listed in website.snippets")

    def test_04_snippet_groups_registered(self):
        arch = self._snippets_arch()
        groups = re.findall(r'snippet-group="([^"]+)"', arch)
        for xmlid in SNIPPET_TEMPLATES:
            group = xmlid.split(".")[1]
            with self.subTest(group=group):
                self.assertIn(group, groups)

    def test_05_snippet_thumbnails_exist(self):
        arch = self._snippets_arch()
        thumbs = set(re.findall(
            r't-thumbnail="(/theme_levelup/[^"]+)"', arch))
        self.assertTrue(thumbs)
        for thumb in thumbs:
            with self.subTest(thumb=thumb):
                self.assertTrue(module_file_exists(thumb), f"Missing {thumb}")

    def test_06_snippet_images_exist(self):
        for xmlid in SNIPPET_TEMPLATES:
            for src in IMG_SRC_RE.findall(self._render(xmlid)):
                with self.subTest(xmlid=xmlid, src=src):
                    self.assertTrue(src.startswith("/theme_levelup/"))
                    self.assertTrue(module_file_exists(src), f"Missing {src}")

    def test_07_testimonial_carousel_targets_match(self):
        self._assert_carousel_consistent("theme_levelup.client_testimonial")

    def test_08_blog_carousel_targets_match(self):
        self._assert_carousel_consistent("theme_levelup.latest_blog")

    def _assert_carousel_consistent(self, xmlid):
        html = self._render(xmlid)
        ids = re.findall(r'id="(myCarousel\d+)"', html)
        self.assertEqual(len(ids), 1, "Expected exactly one carousel id")
        targets = set(re.findall(r'data-bs-target="#([^"]+)"', html))
        self.assertEqual(targets, {ids[0]},
                         "Indicators/arrows must target the carousel id")
        slides = html.count("carousel-item")
        indicators = len(re.findall(r'data-bs-slide-to="\d+"', html))
        self.assertEqual(slides, indicators)
        self.assertEqual(html.count("carousel-item active"), 1)

    def test_09_feature_accordion_targets_match(self):
        html = self._render("theme_levelup.latest_features")
        parent = re.search(r'id="(accordion_\d+)"', html).group(1)
        targets = re.findall(r'data-bs-target="#([^"]+)"', html)
        panels = re.findall(r'id="(acc_content_\d+_\d+)"', html)
        self.assertEqual(len(targets), 4)
        self.assertEqual(targets, panels)
        for p in re.findall(r'data-bs-parent="#([^"]+)"', html):
            self.assertEqual(p, parent)
        self.assertEqual(html.count("collapse show"), 1)

    def test_10_carousel_ids_unique_per_drop(self):
        """Two drops of the same carousel snippet should not share ids."""
        first = re.search(r'id="(myCarousel\d+)"',
                          self._render("theme_levelup.latest_blog")).group(1)
        second = re.search(r'id="(myCarousel\d+)"',
                           self._render("theme_levelup.latest_blog")).group(1)
        # microsecond-based ids: equal only if rendered in the same microsecond
        self.assertNotEqual(first, second)

    def test_11_excited_contact_link(self):
        html = self._render("theme_levelup.excited")
        self.assertIn('href="/contactus#s_website_form_nav"', html)
