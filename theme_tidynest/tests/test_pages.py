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
from unittest.mock import patch

from odoo import http
from odoo.tests import HttpCase, tagged

from .common import apply_theme


@tagged('post_install', '-at_install')
class TestTidyNestPages(HttpCase):
    """Public pages, snippets, header templates and testimonials."""

    @classmethod
    def setUpClass(cls):
        """Apply the theme to the website."""
        super().setUpClass()
        apply_theme(cls.env)

    def test_pages_render(self):
        """Test that pages render."""
        for url in ('/', '/services', '/why-tidynest', '/how-it-works',
                    '/contactus', '/web/login'):
            with self.subTest(url=url):
                self.assertEqual(self.url_open(url).status_code, 200)

    def test_home_has_booking_cta(self):
        """Test that home has booking cta."""
        self.assertIn('/booking', self.url_open('/').text)

    def test_header_templates_render(self):
        """Test the booking pages with every header of the website builder."""
        website = self.env['website'].search([], limit=1)
        utils = self.env['theme.utils'].with_context(website_id=website.id)
        headers = [
            key for key in utils._header_templates
            if self.env.ref(key, raise_if_not_found=False)]
        self.assertGreater(len(headers), 1)
        for header in headers:
            with self.subTest(header=header):
                for other in headers:
                    utils.disable_view(other)
                utils.enable_view(header)
                response = self.url_open('/')
                self.assertEqual(response.status_code, 200)
                self.assertIn('<header', response.text)

    def test_mobile_menu_has_logo(self):
        """Test that the mobile menu opens with the logo."""
        page = self.url_open('/')
        self.assertIn('tn-mm-logo', page.text)

    def test_user_menu_is_account_card(self):
        """Test that the signed-in user gets the initials button and card."""
        self.authenticate('admin', 'admin')
        page = self.url_open('/')
        self.assertIn('tn-acct-initials', page.text)
        self.assertIn('tn-acct-who', page.text)
        self.assertIn('Sign out', page.text)

    def test_reviews_route_renders_records(self):
        """Test that reviews route renders records."""
        self.env['tidynest.testimonial'].create({
            'name': 'Reviewer', 'quote': 'Spotless!', 'rating': '5'})
        result = self.make_jsonrpc_request('/tidynest/reviews', {})
        self.assertIn('Spotless!', result)

    def test_footer_newsletter_and_wordmark(self):
        """Test that footer newsletter and wordmark."""
        page = self.url_open('/').text
        self.assertIn('tn-site-footer', page)
        self.assertIn('js_subscribe', page)

    def test_newsletter_subscription(self):
        """Test that newsletter subscription."""
        page = self.url_open('/').text
        list_id = self.env.ref('mass_mailing.mailing_list_data').id
        self.assertIn('data-list-id="%s"' % list_id, page)
        for name in ('js_subscribe_btn', 'js_subscribe_wrap',
                     'js_subscribed_wrap', 'form-control js_subscribe_value'):
            self.assertIn(name, page)
        result = self.make_jsonrpc_request('/website_mass_mailing/subscribe', {
            'list_id': list_id, 'value': 'news@example.com',
            'subscription_type': 'email'})
        self.assertEqual(result.get('toast_type'), 'success')
        self.assertTrue(self.env['mailing.contact'].search(
            [('email', '=', 'news@example.com')]))

    def test_signup_page_is_open(self):
        """Test that signup page is open."""
        website = self.env['website'].search([], limit=1)
        website.auth_signup_uninvited = 'b2c'
        response = self.url_open('/web/signup')
        self.assertEqual(response.status_code, 200)
        self.assertIn('tn-bk-tabs', response.text)

    def test_reviews_route_without_records(self):
        """Test that the reviews route is empty without testimonials."""
        self.env['tidynest.testimonial'].search([]).unlink()
        self.assertEqual(self.make_jsonrpc_request('/tidynest/reviews', {}), '')

    def test_theme_install_hook(self):
        """Test the defaults that the theme sets on a website."""
        website = self.env['website'].search([], limit=1)
        website.auth_signup_uninvited = 'b2b'
        view = self.env['ir.ui.view'].create({
            'name': 'tn placeholder', 'type': 'qweb',
            'key': 'theme_tidynest.tn_placeholder_test',
            'website_id': website.id,
            'arch_db': '<t t-name="theme_tidynest.tn_placeholder_test">'
                       '<p>tidynest_mailing_list</p></t>'})
        menu = self.env['website.menu'].create({
            'name': 'Contact us', 'url': '/contactus',
            'website_id': website.id, 'parent_id': website.menu_id.id})
        utils = self.env['theme.utils'].with_context(website_id=website.id)
        utils._theme_tidynest_post_copy(None)
        self.assertEqual(website.auth_signup_uninvited, 'b2c')
        self.assertTrue(website.logo)
        self.assertNotIn('tidynest_mailing_list', view.arch_db)
        self.assertFalse(menu.exists())
        utils._theme_tidynest_post_copy(None)
        self.assertEqual(website.auth_signup_uninvited, 'b2c')

    def test_theme_load_keeps_other_themes(self):
        """Test that only a load of this theme resolves its placeholders."""
        website = self.env['website'].search([], limit=1)
        modules = self.env['ir.module.module']
        utils = self.env.registry['theme.utils']
        with patch.object(utils, '_tidynest_resolve_placeholders') as resolve:
            modules.search([('name', '=', 'website')])._theme_load(website)
            resolve.assert_not_called()
            self.env.ref('base.module_theme_tidynest')._theme_load(website)
            resolve.assert_called_once_with(website)

    def test_contact_form_creates_lead(self):
        """Test that the contact form of the theme creates a lead."""
        self.authenticate(None, None)
        page = self.url_open('/contactus').text
        self.assertIn('data-model_name="crm.lead"', page)
        response = self.url_open('/website/form/crm.lead', data={
            'csrf_token': http.Request.csrf_token(self),
            'name': 'Our services',
            'contact_name': 'Contact Tester',
            'email_from': 'contact.tester@example.com',
            'phone': '+1 555 0100',
            'description': 'Do you clean offices as well?',
        })
        self.assertEqual(response.status_code, 200)
        lead = self.env['crm.lead'].search(
            [('email_from', '=', 'contact.tester@example.com')])
        self.assertEqual(response.json().get('id'), lead.id)
        self.assertEqual(lead.name, 'Our services')
