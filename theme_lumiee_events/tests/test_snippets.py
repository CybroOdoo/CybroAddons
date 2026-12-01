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
class TestLumieeEventsSnippets(common.TransactionCase):
    """Test suite for Lumiee Events snippet definitions, palette registration, and options."""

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
        self.snippets = [
            'theme_lumiee_events.le_hero_banner',
            'theme_lumiee_events.le_brochure_section',
            'theme_lumiee_events.le_pricing_cards_home',
            'theme_lumiee_events.le_gallery_grid_home',
            'theme_lumiee_events.le_contact_form_home',
            'theme_lumiee_events.le_faq_section',
            'theme_lumiee_events.le_page_hero',
            'theme_lumiee_events.le_services_grid',
            'theme_lumiee_events.le_process_steps',
            'theme_lumiee_events.le_gallery_filter',
            'theme_lumiee_events.le_pricing_cards',
            'theme_lumiee_events.le_comparison_table',
            'theme_lumiee_events.le_contact_info_cards',
            'theme_lumiee_events.le_contact_form',
        ]
        self.snippet_palette_registrations = [
            'theme_lumiee_events.le_hero_banner_snippet',
            'theme_lumiee_events.le_brochure_section_snippet',
            'theme_lumiee_events.le_pricing_cards_home_snippet',
            'theme_lumiee_events.le_gallery_grid_home_snippet',
            'theme_lumiee_events.le_contact_form_home_snippet',
            'theme_lumiee_events.le_faq_section_snippet',
            'theme_lumiee_events.le_page_hero_snippet',
            'theme_lumiee_events.le_services_grid_snippet',
            'theme_lumiee_events.le_process_steps_snippet',
            'theme_lumiee_events.le_gallery_filter_snippet',
            'theme_lumiee_events.le_pricing_cards_snippet',
            'theme_lumiee_events.le_comparison_table_snippet',
            'theme_lumiee_events.le_contact_info_cards_snippet',
            'theme_lumiee_events.le_contact_form_snippet',
        ]

    def test_01_snippet_groups_registration(self):
        """Verify that Lumiee Events registers its custom snippet category container."""
        group_view = self.env.ref('theme_lumiee_events.le_snippet_groups', raise_if_not_found=False)
        self.assertTrue(group_view, "Snippet group view 'le_snippet_groups' must exist.")
        self.assertIn('snippet_lumiee_events', group_view.arch, "Snippet group must declare #snippet_lumiee_events panel.")
        self.assertIn('Lumiee Events Sections', group_view.arch, "Snippet group title must be present.")

    def test_02_snippet_templates_exist(self):
        """Verify that all 14 snippet templates are registered and active in ir.ui.view."""
        for xml_id in self.snippets:
            view = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(view, f"Snippet template '{xml_id}' must exist.")
            self.assertTrue(view.active, f"Snippet template '{xml_id}' must be active.")

    def test_03_snippet_palette_registrations_exist(self):
        """Verify that all 14 snippet palette registration templates exist and inherit website.snippets."""
        for xml_id in self.snippet_palette_registrations:
            view = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(view, f"Snippet palette registration '{xml_id}' must exist.")
            self.assertTrue(view.active, f"Snippet registration '{xml_id}' must be active.")
            self.assertIn('t-snippet', view.arch, f"Registration '{xml_id}' must contain t-snippet directive.")

    def test_04_snippet_rendering(self):
        """Verify that every snippet template can be rendered by QWeb without errors."""
        with MockRequest(self.env, website=self.website):
            for snippet_xml_id in self.snippets:
                rendered = self.env['ir.qweb']._render(snippet_xml_id, {'main_object': self.website})
                self.assertTrue(rendered, f"Snippet '{snippet_xml_id}' should render non-empty content.")
                self.assertIsInstance(rendered, str, f"Rendered output of '{snippet_xml_id}' should be a string.")

    def test_05_snippet_options(self):
        """Verify that snippet options template exists and configures MultipleItems and move hooks."""
        options_view = self.env.ref('theme_lumiee_events.le_snippet_options', raise_if_not_found=False)
        self.assertTrue(options_view, "Snippet options view 'le_snippet_options' must exist.")
        arch = options_view.arch

        # MultipleItems selectors
        self.assertIn('.le-services-section', arch, "Options should cover .le-services-section.")
        self.assertIn('.le-process-section', arch, "Options should cover .le-process-section.")
        self.assertIn('.le-pricing-section', arch, "Options should cover .le-pricing-section.")
        self.assertIn('.le-faq-section', arch, "Options should cover .le-faq-section.")
        self.assertIn('.le-contact-page-section', arch, "Options should cover .le-contact-page-section.")
        self.assertIn('.le-gallery-section', arch, "Options should cover .le-gallery-section.")

        # Reordering / SnippetMove hooks
        self.assertIn('.le-service-card', arch, "Item selectors should include .le-service-card.")
        self.assertIn('.le-step', arch, "Item selectors should include .le-step.")
        self.assertIn('.le-card', arch, "Item selectors should include .le-card.")
        self.assertIn('.le-faq-item', arch, "Item selectors should include .le-faq-item.")
        self.assertIn('.le-info-card', arch, "Item selectors should include .le-info-card.")
        self.assertIn('.le-gallery-item', arch, "Item selectors should include .le-gallery-item.")
        self.assertIn('.le-filter-btn', arch, "Item selectors should include .le-filter-btn.")
        self.assertIn('.le-comparison-table tbody tr', arch, "Item selectors should include table row.")
