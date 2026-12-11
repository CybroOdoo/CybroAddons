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

from odoo.tests import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestConverzaTheme(TransactionCase):
    """Data loaded by the theme: pages, views and menu templates."""

    PAGES = {
        'theme_converza.about_us_page': '/aboutus',
        'theme_converza.case_study_page': '/case-studies',
        'theme_converza.pricing_page_record': '/pricing',
        'theme_converza.result_page_record': '/result',
        'theme_converza.services_page_record': '/services',
    }
    MENUS = {
        'theme_converza.theme_converza_menu_services': '/services',
        'theme_converza.theme_converza_menu_result': '/result',
        'theme_converza.theme_converza_menu_case_studies': '/case-studies',
        'theme_converza.theme_converza_menu_pricing': '/pricing',
        'theme_converza.theme_converza_menu_contactus': '/contactus',
    }

    def test_pages_are_published_with_expected_url(self):
        for xmlid, url in self.PAGES.items():
            page = self.env.ref(xmlid)
            self.assertEqual(page.url, url, xmlid)
            self.assertTrue(page.is_published, xmlid)
            self.assertTrue(page.view_id.active, xmlid)

    def test_menu_templates_exist(self):
        for xmlid, url in self.MENUS.items():
            menu = self.env.ref(xmlid)
            self.assertEqual(menu.url, url, xmlid)
            self.assertTrue(menu.name, xmlid)

    def test_menus_do_not_duplicate_core_entries(self):
        names = {self.env.ref(x).name for x in self.MENUS}
        for core in ('Home', 'Shop', 'Blog'):
            self.assertNotIn(core, names)

    def test_theme_views_are_valid_qweb(self):
        views = self.env['ir.ui.view'].search([
            ('key', 'like', 'theme_converza.%'),
        ])
        self.assertTrue(views)
        for view in views:
            # Combined arch computation fails on a broken inheritance.
            self.assertTrue(view._get_combined_arch() is not None, view.key)


@tagged('post_install', '-at_install')
class TestConverzaEditorStructure(TransactionCase):
    """Guards for the website builder: editable drop zones and forms."""

    PAGE_VIEWS = (
        'theme_converza.about_us', 'theme_converza.case_study',
        'theme_converza.pricing', 'theme_converza.result',
        'theme_converza.services',
    )

    def _tree(self, xmlid):
        from lxml import etree
        return etree.fromstring(self.env.ref(xmlid).arch.encode())

    def test_page_wrap_has_no_qweb_directive(self):
        """A QWeb directive inside #wrap stops the builder from treating
        it as an editable area, which disables every snippet."""
        for xmlid in self.PAGE_VIEWS:
            wrap = self._tree(xmlid).xpath("//*[@id='wrap']")[0]
            for el in wrap.iter():
                if not isinstance(el.tag, str):
                    continue
                for attr in el.attrib:
                    self.assertFalse(
                        attr.startswith('t-'),
                        '%s: %s on <%s> inside #wrap' % (xmlid, attr, el.tag))

    def test_form_fields_are_model_fields_or_custom(self):
        """Fields that are not marked custom are whitelisted on mail.mail
        by the form builder, so they must be real fields."""
        mail_fields = self.env['mail.mail']._fields
        for xmlid in ('theme_converza.converza_contact_us',
                      'theme_converza.converza_homepage',
                      'theme_converza.services',
                      'theme_converza.s_contact_template'):
            tree = self._tree(xmlid)
            for field in tree.xpath(
                    "//*[contains(@class,'s_website_form_field')]"):
                classes = field.get('class', '').split()
                if 's_website_form_custom' in classes or \
                        's_website_form_dnone' in classes:
                    continue
                for inp in field.xpath('.//*[@name]'):
                    self.assertIn(inp.get('name'), mail_fields,
                                  '%s: %s' % (xmlid, inp.get('name')))

    def test_newsletter_inputs_have_form_control(self):
        """The subscribe interaction reads `.form-control` on click."""
        for xmlid in ('theme_converza.converza_blog',
                      'theme_converza.converza_footer_layout'):
            tree = self._tree(xmlid)
            inputs = tree.xpath(
                "//*[contains(@class,'js_subscribe_value')]")
            self.assertTrue(inputs, xmlid)
            for inp in inputs:
                self.assertIn('form-control', inp.get('class', '').split(),
                              xmlid)

    def test_blog_blocks_are_removable(self):
        tree = self._tree('theme_converza.converza_blog')
        self.assertTrue(tree.xpath(
            "//div[@id='oe_structure_converza_blog_hero']"
            "[contains(@class,'oe_structure')]/section"))


@tagged('post_install', '-at_install')
class TestConverzaPagesRender(HttpCase):
    """Public pages shipped by the theme render without server errors."""

    def test_public_pages_render(self):
        for url in ('/', '/aboutus', '/case-studies', '/pricing', '/result',
                    '/services', '/contactus', '/blog'):
            with self.subTest(url=url):
                response = self.url_open(url)
                self.assertEqual(response.status_code, 200, url)

    def test_blog_renders_featured_and_archive_posts(self):
        website = self.env['website'].browse(1)
        theme = self.env.ref('base.module_theme_converza')
        if website.theme_id != theme:
            website.theme_id = theme
            theme._theme_load(website)
        blog = self.env['blog.blog'].create({'name': 'Travel'})
        self.env['blog.post'].create([
            {
                'name': 'Sierra Tarahumara',
                'subtitle': 'An exciting mix of relaxation and hiking.',
                'blog_id': blog.id,
                'is_published': True,
            },
            {
                'name': 'Second Blog Post',
                'subtitle': 'Archive post subtitle.',
                'blog_id': blog.id,
                'is_published': True,
            },
        ])
        response = self.url_open('/blog')
        self.assertEqual(response.status_code, 200)
        body = response.text
        self.assertIn('Travel', body)
        self.assertIn('Sierra Tarahumara', body)
        self.assertIn('An exciting mix of relaxation and hiking.', body)
        self.assertIn('Second Blog Post', body)
        for href in ('href="/"', 'href="/services"', 'href="/blog"',
                     'href="/result"', 'href="/case-studies"', 'href="/pricing"'):
            self.assertIn(href, body)

    def test_homepage_menu_urls_and_active_state(self):
        website = self.env['website'].browse(1)
        theme = self.env.ref('base.module_theme_converza')
        if website.theme_id != theme:
            website.theme_id = theme
            theme._theme_load(website)
        self.env['website.menu']._converza_fix_theme_menus()
        for url in ('/services', '/result', '/case-studies', '/pricing', '/contactus'):
            menu = self.env['website.menu'].search([
                ('website_id', '=', website.id),
                ('url', '=', url),
            ], limit=1)
            self.assertTrue(menu, f'Missing menu for {url}')
            self.assertNotEqual(menu.url, '#')
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200)
        body = response.text
        for href in ('href="/"', 'href="/services"', 'href="/result"',
                     'href="/case-studies"', 'href="/pricing"', 'href="/contactus"'):
            self.assertIn(href, body)
        self.assertEqual(body.count('cvz_nav_active'), 1)

        self.authenticate('admin', 'admin')
        auth_body = self.url_open('/').text
        self.assertIn('data-icon="person"', auth_body)
        mobile_part = auth_body.split('id="cvz_mobile_menu"', 1)[1]
        self.assertNotIn('o_menu_loading', mobile_part.split('</ul>', 1)[0])
