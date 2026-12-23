# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER GENERAL PUBLIC
#    LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Tests for Theme PowerFit: install data, page rendering, dynamic content,
logged-in header and the front-end behaviour of the theme."""

import ast
import os
import re

from lxml import html

from odoo.tests import HttpCase, tagged

PAGES = ['/', '/aboutus', '/services', '/trainers', '/membership', '/contactus',
         '/privacy-policy', '/terms-of-service']
MODULE_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@tagged('post_install', '-at_install')
class TestThemePowerfit(HttpCase):
    """Checks the install data, pages, header and front-end behaviour of the theme."""

    @classmethod
    def setUpClass(cls):
        """Load the theme on the default website."""
        super().setUpClass()
        website = cls.env.ref('base.default_website')
        theme = cls.env.ref('base.module_theme_powerfit')
        theme._theme_load(website)
        website.theme_id = theme
        cls.website = website

    def _tree(self, url, login=None):
        """Open a URL, optionally logged in, and return the parsed page and its text."""
        if login:
            self.authenticate(login, login)
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200, f"{url} did not return 200")
        return html.fromstring(response.content), response.text

    # ---- install data ---------------------------------------------------

    def test_01_access_rules_and_menus(self):
        """Access rules and menus are created on install."""
        for xml_id in (
            'theme_powerfit.access_hr_employee_powerfit_public',
            'theme_powerfit.access_product_template_powerfit_portal',
            'theme_powerfit.menu_about',
            'theme_powerfit.menu_services',
            'theme_powerfit.menu_trainers',
            'theme_powerfit.menu_membership',
            'theme_powerfit.menu_contactus',
        ):
            self.assertTrue(self.env.ref(xml_id, raise_if_not_found=False), xml_id)

    def test_02_no_removed_qweb_directives(self):
        """The t-esc and t-raw directives are gone in Odoo 20 and would render empty."""
        views = self.env['ir.ui.view'].search([
            ('key', '=like', 'theme_powerfit.%'),
        ])
        self.assertTrue(views)
        for view in views:
            self.assertNotIn('t-esc', view.arch_db or '', view.key)
            self.assertNotIn('t-raw', view.arch_db or '', view.key)

    # ---- pages ----------------------------------------------------------

    def test_03_pages_render(self):
        """Every theme page returns a successful response."""
        for url in PAGES:
            tree, text = self._tree(url)
            self.assertNotIn('Traceback', text, url)
            self.assertTrue(tree.xpath('//nav[@id="navbar"]'), f"navbar missing on {url}")

    def test_04_menu_labels_not_empty(self):
        """Every header menu entry has a visible label."""
        tree, _text = self._tree('/')
        links = tree.xpath('//ul[@id="navLinks"]/li/a')
        labels = [a.text_content().strip() for a in links]
        self.assertGreaterEqual(len(labels), 5)
        self.assertTrue(all(labels), f"empty menu label in {labels}")
        self.assertIn('Contact us', labels)

    def test_05_trainers_page_lists_gym_trainers(self):
        """The Trainers page lists employees marked as gym trainers."""
        self.env['hr.employee'].create({
            'name': 'Powerfit Test Trainer',
            'is_gym_trainer': True,
            'trainer_short_description': 'Strength coach',
        })
        _tree, text = self._tree('/trainers')
        self.assertIn('Powerfit Test Trainer', text)

    def test_06_membership_page_lists_gym_plans(self):
        """The Membership page lists products marked as gym plans."""
        self.env['product.template'].create({
            'name': 'Powerfit Test Plan',
            'is_gym_plan': True,
            'gym_plan_category': 'standard',
            'list_price': 49,
        })
        tree, text = self._tree('/membership')
        self.assertIn('Powerfit Test Plan', text.replace('%20', ' ').replace('+', ' '))
        self.assertTrue(tree.xpath('//a[contains(@href, "/contactus?plan=")]'))

    def test_07_contact_prefill_link_target_exists(self):
        """The membership link target opens the Contact Us form."""
        tree, _text = self._tree('/contactus?plan=Basic&price=20')
        self.assertTrue(tree.xpath('//form[contains(@class, "o_mark_required")]'))

    # ---- logged-in header ----------------------------------------------

    def test_08_logged_in_header_shows_avatar(self):
        """A logged-in user sees their profile photo in the header."""
        self.env['res.users'].create({
            'name': 'PowerFit Tester',
            'login': 'powerfit_tester',
            'password': 'powerfit_tester',
            'group_ids': [(6, 0, [self.env.ref('base.group_portal').id])],
        })
        tree, _text = self._tree('/', login='powerfit_tester')
        imgs = tree.xpath('//div[contains(@class, "nav-right")]//a[contains(@class, "nav-avatar-btn")]//img')
        self.assertTrue(imgs, "user avatar missing in header")
        self.assertTrue(imgs[0].get('src', '').startswith('data:image'))

    def test_09_public_header_shows_sign_in(self):
        """A public visitor sees the Sign In button in the header."""
        tree, _text = self._tree('/')
        self.assertTrue(tree.xpath('//div[contains(@class, "nav-right")]//a[@href="/web/login"]'))

    # ---- front-end behaviour -------------------------------------------

    def test_10_frontend_layout_and_interaction(self):
        """Hero/CTA layers are absolutely positioned and the interaction runs."""
        self.browser_js('/', code="""
            (async () => {
                await new Promise((r) => setTimeout(r, 2500));
                const pos = (sel) => {
                    const el = document.querySelector(sel);
                    return el ? getComputedStyle(el).position : 'missing';
                };
                const problems = [];
                for (const sel of ['.hero > .hero-video-wrap', '.hero > .hero-stats',
                                   '.hero > .hero-scroll', '.final-cta > .final-cta-bg']) {
                    const p = pos(sel);
                    if (p !== 'absolute') { problems.push(sel + ' is ' + p); }
                }
                window.scrollTo(0, 900);
                await new Promise((r) => setTimeout(r, 600));
                if (!document.getElementById('navbar').classList.contains('scrolled')) {
                    problems.push('navbar not .scrolled: theme interaction did not start');
                }
                if (problems.length) { console.error(problems.join('; ')); }
                else { console.log('test successful'); }
            })();
        """)

    def test_11_testimonial_dots_match_positions(self):
        """The testimonial carousel shows one dot per reachable position."""
        self.browser_js('/membership', code="""
            (async () => {
                await new Promise((r) => setTimeout(r, 2500));
                const cards = document.querySelectorAll('#testimonialsTrack .testimonial-card').length;
                const perPage = window.innerWidth <= 768 ? 1 : 2;
                const expected = Math.max(0, cards - perPage) + 1;
                const visible = [...document.querySelectorAll('.carousel-dot')]
                    .filter((d) => getComputedStyle(d).display !== 'none').length;
                if (visible !== expected) {
                    console.error('visible dots ' + visible + ' != positions ' + expected);
                } else { console.log('test successful'); }
            })();
        """)

    # ---- links and files ------------------------------------------------

    def test_12_legal_pages_and_footer_links(self):
        """The legal pages exist and the footer links to them."""
        tree, _text = self._tree('/')
        hrefs = tree.xpath('//footer//div[contains(@class, "footer-legal")]/a/@href')
        self.assertEqual(hrefs, ['/privacy-policy', '/terms-of-service'])
        for url, title in (('/privacy-policy', 'Privacy'), ('/terms-of-service', 'Terms')):
            tree, text = self._tree(url)
            self.assertIn(title, text)
            self.assertTrue(tree.xpath('//div[contains(@class, "legal-content")]//h2'))

    def test_13_no_internal_link_is_broken(self):
        """Every internal link on the theme pages must resolve (no 404)."""
        skipped = ('/web/', '/odoo')
        links = set()
        for url in PAGES:
            tree, _text = self._tree(url)
            for href in tree.xpath('//a/@href'):
                if href.startswith('/') and not href.startswith('//') \
                        and not href.startswith(skipped):
                    links.add(href.split('#')[0].split('?')[0] or '/')
        self.assertIn('/privacy-policy', links)
        for link in sorted(links):
            status = self.url_open(link).status_code
            self.assertLess(status, 400, f"{link} returned {status}")

    def test_14_referenced_files_exist(self):
        """Images, thumbnails and manifest files named in the theme must exist."""
        missing = []
        for folder in ('views', 'static/src/scss', 'static/src/js'):
            for root, _dirs, files in os.walk(os.path.join(MODULE_PATH, folder)):
                for name in files:
                    with open(os.path.join(root, name), encoding='utf-8') as handle:
                        content = handle.read()
                    for path in re.findall(r'/theme_powerfit/static/[^"\')\s]+', content):
                        if not os.path.exists(os.path.join(MODULE_PATH, path[len('/theme_powerfit/'):])):
                            missing.append(f"{name}: {path}")
        with open(os.path.join(MODULE_PATH, '__manifest__.py'), encoding='utf-8') as handle:
            manifest = ast.literal_eval(handle.read())
        listed = manifest['data'] + manifest['images']
        listed += [path for paths in manifest['assets'].values() for path in paths]
        for path in listed:
            path = path.replace('theme_powerfit/', '', 1) if path.startswith('theme_powerfit/') else path
            if not os.path.exists(os.path.join(MODULE_PATH, path)):
                missing.append(f"manifest: {path}")
        self.assertFalse(missing, missing)
