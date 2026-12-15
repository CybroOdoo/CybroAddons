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
"""HTTP tests for the custom pages, header, footer and inherited pages."""
from odoo.tests import HttpCase, tagged

from .common import IMG_SRC_RE, PAGE_TEMPLATES, activate_theme, module_file_exists


@tagged("post_install", "-at_install", "theme_levelup")
class TestLevelupPages(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = activate_theme(cls.env)

    def _get(self, url, expected_status=200):
        response = self.url_open(url)
        self.assertEqual(
            response.status_code, expected_status,
            f"{url} returned {response.status_code}")
        return response.text

    # ------------------------------------------------------------------
    # Controller routes (theme_levelup.py)
    # ------------------------------------------------------------------
    def test_01_about_page(self):
        html = self._get("/about")
        self.assertIn("banner_about about_slider", html)
        self.assertIn("We help brands and companies", html)
        self.assertIn('id="aboutCarousel"', html)
        self.assertIn("Creative People", html)

    def test_02_portfolio_page(self):
        html = self._get("/portfolio")
        self.assertIn("portfolio_grid", html)
        self.assertIn("Creative Portfolio", html)
        self.assertEqual(html.count('class="portfolio_img'), 6)

    def test_03_team_page(self):
        html = self._get("/team")
        self.assertIn("page_team", html)
        self.assertIn("Our Creative Team", html)
        self.assertIn("JOIN THE TEAM", html)

    def test_04_service_page(self):
        html = self._get("/service")
        self.assertIn("service_page", html)
        self.assertIn("Amazing Package", html)
        self.assertIn('id="accordionExample"', html)
        self.assertIn('id="serviceCarousel"', html)

    def test_05_pages_render_for_logged_in_user(self):
        """Portal/user dropdown branches of the header must also render."""
        self.authenticate("admin", "admin")
        for url in PAGE_TEMPLATES.values():
            with self.subTest(url=url):
                self._get(url)

    def test_06_unknown_route_still_404(self):
        self._get("/levelup-does-not-exist", expected_status=404)

    # ------------------------------------------------------------------
    # Inherited layout pieces
    # ------------------------------------------------------------------
    def test_10_header_replaced(self):
        html = self._get("/")
        self.assertIn("header_modern_light", html)
        self.assertIn("navigation fixed-top sticker", html)
        self.assertIn('id="navbarSupportedContent"', html)
        self.assertIn("menu_icon m_color", html)

    def test_11_header_menus_visible(self):
        html = self._get("/")
        for url in ("/about", "/portfolio", "/service", "/team"):
            with self.subTest(url=url):
                self.assertIn(f'href="{url}"', html,
                              f"Menu link {url} missing from header")

    def test_12_footer_replaced(self):
        html = self._get("/")
        self.assertIn('class="footer"', html)
        self.assertIn("footer_brand", html)
        for heading in ("Company", "About", "Useful Link", "Contact"):
            with self.subTest(heading=heading):
                self.assertIn(heading, html)

    def test_13_layout_head_links(self):
        html = self._get("/")
        self.assertIn("bootstrap-icons", html)
        self.assertIn("Red+Hat+Display", html)

    def test_14_contact_page(self):
        html = self._get("/contactus")
        self.assertIn('id="contactus_form"', html)
        self.assertIn("Get in touch with us", html)
        self.assertIn('data-model_name="mail.mail"', html)
        for field in ("name", "email_from", "subject", "description"):
            with self.subTest(field=field):
                self.assertIn(f'name="{field}"', html)
        self.assertIn("s_map", html)

    def test_15_shop_header_icons(self):
        """On /shop the header calls the cart (and wishlist) link templates."""
        html = self._get("/shop")
        self.assertIn("header_modern_light", html)

    def test_16_homepage_not_shop_has_no_cart_block(self):
        html = self._get("/about")
        self.assertNotIn("navbar-icons navbar-nav d-none d-lg-flex", html)

    # ------------------------------------------------------------------
    # Static assets referenced by pages
    # ------------------------------------------------------------------
    def test_20_page_images_absolute_and_exist(self):
        """Every <img> on the custom pages must use an absolute path that
        exists in the module. Relative paths break under /<lang>/ URLs."""
        for url in list(PAGE_TEMPLATES.values()) + ["/contactus"]:
            html = self._get(url)
            for src in IMG_SRC_RE.findall(html):
                if "theme_levelup" not in src:
                    continue
                with self.subTest(url=url, src=src):
                    self.assertTrue(
                        src.startswith("/"),
                        f"Relative image path on {url}: {src}")
                    self.assertTrue(
                        module_file_exists(src),
                        f"Missing image file on {url}: {src}")

    def test_21_frontend_assets_served(self):
        for asset in ("/theme_levelup/static/src/css/style.css",
                      "/theme_levelup/static/src/css/animate.min.css",
                      "/theme_levelup/static/src/css/font.css",
                      "/theme_levelup/static/src/js/index.js"):
            with self.subTest(asset=asset):
                self._get(asset)
