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
from odoo.addons.website.tools import MockRequest


@tagged('post_install', '-at_install')
class TestLumieeEventsViews(common.TransactionCase):
    """Test suite for Lumiee Events QWeb templates and view structures."""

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

    def test_01_view_records_exist(self):
        """Ensure all theme templates and inherited views are registered in ir.ui.view."""
        view_xml_ids = [
            'theme_lumiee_events.le_head_assets',
            'theme_lumiee_events.le_header',
            'theme_lumiee_events.le_footer',
            'theme_lumiee_events.le_home_page',
            'theme_lumiee_events.le_services_page',
            'theme_lumiee_events.le_gallery_page',
            'theme_lumiee_events.le_pricing_page',
            'theme_lumiee_events.le_contact_page',
            'theme_lumiee_events.le_contactus_thanks',
        ]
        for xml_id in view_xml_ids:
            view = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(view, f"View with XML ID '{xml_id}' must exist.")
            self.assertTrue(view.active, f"View with XML ID '{xml_id}' must be active.")

    def test_02_header_structure(self):
        """Verify the custom header layout structure and essential navigation components."""
        header_view = self.env.ref('theme_lumiee_events.le_header')
        arch = header_view.arch

        self.assertIn('le-navbar', arch, "Header should contain le-navbar class.")
        self.assertIn('leMainHeader', arch, "Header should contain leMainHeader id.")
        self.assertIn('/theme_lumiee_events/static/src/img/logo.png', arch, "Header should reference theme logo.")
        self.assertIn('top_menu', arch, "Header should include top_menu navigation.")
        self.assertIn('leMobileToggle', arch, "Header should include mobile menu toggle.")
        self.assertIn('leMobileMenu', arch, "Header should include mobile menu drawer.")
        self.assertIn('/contact', arch, "Header should include CTA link to /contact.")
        self.assertIn('Get Started', arch, "Header should include CTA button text 'Get Started'.")

    def test_03_footer_structure(self):
        """Verify the custom footer layout structure and social / legal links."""
        footer_view = self.env.ref('theme_lumiee_events.le_footer')
        arch = footer_view.arch

        self.assertIn('le-ft-wrap', arch, "Footer should contain le-ft-wrap class.")
        self.assertIn('le-ft-cta', arch, "Footer should contain CTA banner.")
        self.assertIn('/theme_lumiee_events/static/src/img/logo-white.png', arch, "Footer should reference white theme logo.")
        self.assertIn('/services', arch, "Footer should link to /services.")
        self.assertIn('/gallery', arch, "Footer should link to /gallery.")
        self.assertIn('/pricing', arch, "Footer should link to /pricing.")
        self.assertIn('/contact', arch, "Footer should link to /contact.")
        self.assertIn('fa-twitter', arch, "Footer should include Twitter icon.")
        self.assertIn('fa-instagram', arch, "Footer should include Instagram icon.")
        self.assertIn('fa-linkedin', arch, "Footer should include LinkedIn icon.")
        self.assertIn('Lumiee Events', arch, "Footer should state theme company name.")

    def test_04_home_page_structure(self):
        """Verify that homepage template replaces the default wrap with theme sections."""
        home_view = self.env.ref('theme_lumiee_events.le_home_page')
        arch = home_view.arch

        self.assertIn('data-snippet="le_hero_banner"', arch, "Home should contain hero banner snippet.")
        self.assertIn('data-snippet="le_brochure_section"', arch, "Home should contain brochure snippet.")
        self.assertIn('data-snippet="le_pricing_cards_home"', arch, "Home should contain pricing cards snippet.")
        self.assertIn('data-snippet="le_gallery_grid_home"', arch, "Home should contain gallery grid snippet.")
        self.assertIn('data-snippet="le_contact_form_home"', arch, "Home should contain contact form snippet.")
        self.assertIn('data-snippet="le_faq_section"', arch, "Home should contain FAQ snippet.")

    def test_05_contact_form_structure(self):
        """Verify that contact form template is configured with Odoo website form standards."""
        contact_view = self.env.ref('theme_lumiee_events.le_contact_page')
        arch = contact_view.arch

        self.assertIn('action="/website/form/"', arch, "Contact form must submit to /website/form/.")
        self.assertIn('data-model_name="mail.mail"', arch, "Contact form must target mail.mail model.")
        self.assertIn('data-success-page="/contactus-thank-you"', arch, "Contact form must redirect to thank-you page.")
        self.assertIn('name="name"', arch, "Contact form must include name field.")
        self.assertIn('name="last_name"', arch, "Contact form must include last_name field.")
        self.assertIn('name="email_from"', arch, "Contact form must include email_from field.")
        self.assertIn('name="phone"', arch, "Contact form must include phone field.")
        self.assertIn('name="subject"', arch, "Contact form must include subject field.")
        self.assertIn('name="event_date"', arch, "Contact form must include event_date field.")
        self.assertIn('name="description"', arch, "Contact form must include description field.")

    def test_06_render_page_templates(self):
        """Verify that all custom page templates can be rendered by QWeb without errors."""
        templates_to_render = [
            'theme_lumiee_events.le_services_page',
            'theme_lumiee_events.le_gallery_page',
            'theme_lumiee_events.le_pricing_page',
            'theme_lumiee_events.le_contact_page',
            'theme_lumiee_events.le_contactus_thanks',
        ]
        with MockRequest(self.env, website=self.website):
            for tpl in templates_to_render:
                rendered = self.env['ir.qweb']._render(tpl, {'main_object': self.website})
                self.assertTrue(rendered, f"Template '{tpl}' should render non-empty output.")
                self.assertIsInstance(rendered, str, f"Rendered output of '{tpl}' should be a string.")
