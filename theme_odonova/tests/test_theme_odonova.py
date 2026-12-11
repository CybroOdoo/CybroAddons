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
#############################################################################
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeOdoNova(HttpCase):
    """Apply the theme to a website and check what visitors get."""

    @classmethod
    def setUpClass(cls):
        """Load the theme on the default website."""
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        # The consultation form is only signed when it has a recipient
        cls.website.company_id.email = 'company@example.com'
        cls.theme = cls.env.ref('base.module_theme_odonova')
        cls.website.theme_id = cls.theme
        cls.theme.with_context(apply_new_theme=True)._theme_load(cls.website)

    def _get(self, url):
        """Return the HTML of a page that must answer successfully."""
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200, url)
        return response.text

    def test_pages_render(self):
        """Every page of the design shows its blocks."""
        pages = {
            '/': ['s_odonova_hero', 's_odonova_stats_clients',
                  's_odonova_modules'],
            '/about_us': ['s_odonova_about_mission', 's_odonova_about_team'],
            '/industries': ['s_odonova_industries_featured', 's_odonova_industries_grid'],
            '/case-studies': ['s_odonova_cases_featured', 's_odonova_cases_grid'],
            '/contactus': ['s_odonova_consultation', 'website_form_signature',
                           'data-for="odonova_consultation_form"'],
            '/contactus-thank-you': ['s_odonova_thanks'],
        }
        for url, markers in pages.items():
            html = self._get(url)
            for marker in markers:
                self.assertIn(marker, html, url)

    def test_external_ids_of_version_19(self):
        """Ids published in 19.0 stay, so an upgrade keeps the user records."""
        views = [
            'theme_head_inject',
            'theme_header_cta', 'theme_hide_default_footer',
            'theme_custom_footer', 'theme_odonova_homepage',
            'theme_login_layout', 'theme_login_form_wrap',
            'theme_login_oauth', 'odonova_contactus_override',
            'contactus_thank_you_template', 'about_template', 'about_content',
            'industries_template', 'industries_content',
            'case_studies_template', 'case_studies_content',
            'odonova_snippets',
        ] + ['s_odonova_' + name for name in (
            'hero', 'stats_clients', 'services', 'modules', 'cta',
            'industries_hero', 'industries_featured', 'industries_grid',
            'cases_hero', 'cases_featured', 'cases_grid', 'about_hero',
            'about_mission', 'about_values', 'about_team', 'consultation',
            'retail_ecommerce', 'clients_ticker')]
        for name in views:
            record = self.env.ref('theme_odonova.' + name)
            self.assertEqual(record._name, 'theme.ir.ui.view', name)
        pages = {'about_page': '/about_us', 'industries_page': '/industries',
                 'case_studies_page': '/case-studies',
                 'contactus_thank_you_page': '/contactus-thank-you'}
        for name, url in pages.items():
            self.assertEqual(self.env.ref('theme_odonova.' + name).url, url)

    def test_other_menus_are_left_alone(self):
        """A menu of another theme gets no OdoNova address."""
        menu = self.env['theme.website.menu'].create(
            {'name': 'Other', 'url': '/other'})
        values = menu._convert_to_base_model(self.website)
        self.assertNotIn('manual_url', values)

    def test_blocks_are_saved_in_their_page(self):
        """Editing a block on a page must not change the block template."""
        for page in ('theme_odonova.theme_odonova_homepage', 'theme_odonova.about_template',
                     'theme_odonova.industries_template', 'theme_odonova.case_studies_template'):
            arch = self.env.ref(page).arch
            self.assertNotIn('t-snippet-call', arch, page)
            self.assertIn('s_odonova_cta', arch, page)

    def test_login_keeps_standard_form(self):
        """The restyled login page keeps the standard sign in form."""
        html = self._get('/web/login')
        for marker in ('o_odonova_login', 'oe_login_form', 'csrf_token', 'o_show_password'):
            self.assertIn(marker, html)

    def test_menus_survive_theme_update(self):
        """Reloading the theme keeps the anchor address of the Services menu."""
        self.theme._theme_load(self.website)
        menus = self.website.menu_id.child_id
        services = menus.filtered(lambda menu: menu.name == 'Services')
        self.assertEqual(services.url, '/#s_odonova_services')
        pages = self.env['website.page'].search([('website_id', '!=', False)])
        self.assertIn('/about_us', pages.mapped('url'))
        self.assertTrue({'Industries', 'Case Studies', 'About'}.issubset(menus.mapped('name')))

    def test_header_templates_render(self):
        """Every header template of the website builder still renders."""
        utils = self.env['theme.utils'].with_context(website_id=self.website.id)
        for template in utils._header_templates:
            utils.enable_view(template)
            self.assertIn('<header', self._get('/'), template)
