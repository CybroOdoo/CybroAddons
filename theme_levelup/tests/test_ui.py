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
"""Browser tours for the frontend behaviour (index.js, carousels, accordions)."""
from odoo.tests import HttpCase, tagged

from .common import activate_theme


@tagged("post_install", "-at_install", "theme_levelup")
class TestLevelupUi(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        activate_theme(cls.env)

    def test_01_sticky_header_on_scroll(self):
        self.start_tour("/about", "theme_levelup_sticky_header")

    def test_02_service_page_widgets(self):
        self.start_tour("/service", "theme_levelup_service_widgets")

    def test_03_pages_no_js_errors(self):
        # start_tour fails on any console error, so a trivial tour
        # doubles as a JS smoke test for each page.
        for url in ("/", "/portfolio", "/team", "/contactus"):
            with self.subTest(url=url):
                self.start_tour(url, "theme_levelup_smoke")
