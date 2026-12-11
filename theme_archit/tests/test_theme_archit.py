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
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeArchit(HttpCase):
    """Functional tests for Theme Archit views, snippets, forms, and pages."""

    SNIPPET_XML_IDS = [
        'theme_archit.about_snippet',
        'theme_archit.about_banner',
        'theme_archit.about_job_form',
        'theme_archit.about_partner',
        'theme_archit.blank',
        'theme_archit.blog',
        'theme_archit.blog_banner',
        'theme_archit.contact',
        'theme_archit.contact_banner',
        'theme_archit.error',
        'theme_archit.index',
        'theme_archit.index_about',
        'theme_archit.index_banner',
        'theme_archit.projects',
        'theme_archit.recognition',
        'theme_archit.single_blog',
        'theme_archit.single_project',
    ]

    def _activate_theme(self):
        """Load theme_archit onto the default website as on theme switch."""
        website = self.env.ref('base.default_website')
        module = self.env['ir.module.module'].search([
            ('name', '=', 'theme_archit'),
        ], limit=1)
        self.assertTrue(module, "theme_archit module record should exist.")
        if website.theme_id != module:
            self.env['ir.module.module'].sudo()._theme_remove(website)
            website.sudo().theme_id = module
            module.sudo().with_context(apply_new_theme=True)._theme_load(
                website
            )
        return website

    def test_01_module_and_templates_installed(self):
        """Verify theme_archit and its core templates are installed."""
        module = self.env['ir.module.module'].search([
            ('name', '=', 'theme_archit'),
        ], limit=1)
        self.assertTrue(module, "theme_archit module record should exist.")
        self.assertEqual(
            module.state, 'installed',
            "theme_archit should be in installed state.",
        )

        core_xml_ids = [
            'theme_archit.footer_archit',
            'theme_archit.template_header_default_inherited',
            'theme_archit.template_header_mobile_inherited',
            'theme_archit.inherit_login_page',
            *self.SNIPPET_XML_IDS,
        ]
        for xml_id in core_xml_ids:
            view = self.env.ref(xml_id, raise_if_not_found=False)
            self.assertTrue(view, f"Template {xml_id} should exist.")

    def test_02_render_all_snippets_and_forms(self):
        """Activate theme, render all snippets, and validate forms."""
        website = self._activate_theme()
        ir_ui_view = self.env['ir.ui.view'].with_context(website_id=website.id)
        render_values = {
            'user_id': self.env.user,
            'res_company': website.company_id,
            'test_mode_enabled': True,
        }

        with MockRequest(self.env, website=website):
            for xml_id in self.SNIPPET_XML_IDS:
                rendered = ir_ui_view._render_template(
                    xml_id, values=dict(render_values)
                )
                html_str = str(rendered)
                self.assertTrue(
                    html_str.strip(),
                    f"Snippet {xml_id} rendered empty output.",
                )
                self.assertIn(
                    '<section', html_str,
                    f"Snippet {xml_id} missing <section>.",
                )

            for form_xml_id in (
                'theme_archit.about_job_form',
                'theme_archit.contact',
                'theme_archit.single_blog',
            ):
                form_html = str(
                    ir_ui_view._render_template(
                        form_xml_id, values=dict(render_values)
                    )
                )
                self.assertIn('action="/website/form/"', form_html)
                self.assertIn('data-model_name="mail.mail"', form_html)
                self.assertIn('s_website_form_send', form_html)
                self.assertIn('name="csrf_token"', form_html)

            job_html = str(
                ir_ui_view._render_template(
                    'theme_archit.about_job_form',
                    values=dict(render_values),
                )
            )
            self.assertIn('<select', job_html)
            self.assertIn('name="subject"', job_html)

    def test_03_snippets_registered_in_palette(self):
        """Verify custom snippets are registered in website.snippets."""
        website = self._activate_theme()
        with MockRequest(self.env, website=website):
            snippets_html = str(
                self.env['ir.ui.view']
                .with_context(website_id=website.id)
                .render_public_asset('website.snippets')
            )
        for xml_id in self.SNIPPET_XML_IDS:
            snippet_key = xml_id.split('.')[-1]
            self.assertIn(
                f'data-oe-snippet-key="{snippet_key}"',
                snippets_html,
                f"Snippet {xml_id} should appear in website.snippets palette.",
            )

    def test_04_http_pages_and_login_render(self):
        """Verify homepage, contactus, and login page return HTTP 200."""
        self._activate_theme()

        home_res = self.url_open('/')
        self.assertEqual(home_res.status_code, 200)
        self.assertIn(
            b'/theme_archit/static/src/img/logo/logo11.png', home_res.content
        )
        self.assertIn(b'footer_bottom', home_res.content)

        login_res = self.url_open('/web/login')
        self.assertEqual(login_res.status_code, 200)
        self.assertIn(b'login_enter', login_res.content)
        self.assertIn(b'login_template', login_res.content)

        contact_res = self.url_open('/contactus')
        self.assertEqual(contact_res.status_code, 200)
