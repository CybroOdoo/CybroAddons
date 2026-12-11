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

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeRozzPages(HttpCase):
    """Check that the pages added by Theme Rozz are available and render."""

    def test_page_templates_exist(self):
        for xml_id in (
            'cts_theme_rozz.rozz_about_page',
            'cts_theme_rozz.rozz_services_page',
            'cts_theme_rozz.rozz_project_page',
            'cts_theme_rozz.rozz_portfolio_details_page',
            'cts_theme_rozz.rozz_team_page',
        ):
            with self.subTest(xml_id=xml_id):
                self.assertTrue(self.env.ref(xml_id, raise_if_not_found=False))

    def test_theme_pages_render(self):
        for path in (
            '/about_theme_rozz',
            '/services_theme_rozz',
            '/project_theme_rozz',
            '/project_details_theme_rozz',
            '/team_theme_rozz',
            '/contactus',
        ):
            with self.subTest(path=path):
                response = self.url_open(path)
                self.assertEqual(response.status_code, 200)

    def test_contact_form_template(self):
        """The contact form is wired to the website form controller."""
        view = self.env.ref('cts_theme_rozz.rozz_contactus_form')
        arch = view.arch
        self.assertIn('id="contactus_form"', arch)
        self.assertIn('action="/website/form/"', arch)
        self.assertIn('data-model_name="mail.mail"', arch)
        self.assertIn('name="email_from"', arch)
        self.assertIn('name="subject"', arch)

    def test_banner_snippet_and_counter(self):
        """The banner snippet is registered and holds the four counters."""
        snippet = self.env.ref('cts_theme_rozz.s_rozz_banner')
        for attr in (
            'data-exp-count',
            'data-happy-count',
            'data-project-count',
            'data-active-count',
        ):
            with self.subTest(attr=attr):
                self.assertIn(attr, snippet.arch)
        self.assertIn('counter-area', snippet.arch)
        registration = self.env.ref('cts_theme_rozz.cts_theme_rozz_banner')
        self.assertIn('cts_theme_rozz.s_rozz_banner', registration.arch)

    def test_newsletter_subscribe_forms_and_endpoint(self):
        """Subscribe and newsletter forms post to the subscribe controller and store records."""
        for xml_id in (
            'cts_theme_rozz.s_rozz_subscribe_snippet',
            'cts_theme_rozz.s_rozz_portfolio_details',
        ):
            with self.subTest(xml_id=xml_id):
                view = self.env.ref(xml_id)
                self.assertIn('action="/cts_theme_rozz/subscribe"', view.arch)
                self.assertIn('method="post"', view.arch)
                self.assertNotIn('action="/contactus"', view.arch)

        invalid_resp = self.url_open(
            '/cts_theme_rozz/subscribe',
            data={'email_from': 'not-an-email'},
        )
        self.assertEqual(invalid_resp.status_code, 400)

        test_email = 'rozz.subscriber@example.com'
        valid_resp = self.url_open(
            '/cts_theme_rozz/subscribe',
            data={'email_from': test_email},
        )
        self.assertEqual(valid_resp.status_code, 200)
        partner = self.env['res.partner'].search([('email', '=', test_email)], limit=1)
        self.assertTrue(partner)
        mail_rec = self.env['mail.mail'].search([('email_from', '=', test_email)], limit=1)
        self.assertTrue(mail_rec)

    def test_no_placeholder_hash_links_in_snippets(self):
        """Portfolio, About Us, and Portfolio Details snippets use real routes."""
        for xml_id in (
            'cts_theme_rozz.s_rozz_portfolio_page',
            'cts_theme_rozz.rozz_project_page',
            'cts_theme_rozz.s_rozz_aboutus',
            'cts_theme_rozz.s_rozz_portfolio_details',
            'cts_theme_rozz.rozz_portfolio_details_page',
        ):
            with self.subTest(xml_id=xml_id):
                view = self.env.ref(xml_id)
                self.assertNotIn('href="#"', view.arch)

