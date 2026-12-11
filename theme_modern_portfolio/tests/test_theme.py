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
import re

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThemeModernPortfolio(HttpCase):
    """Tests for the pages, projects and contact form of the theme."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].search([], limit=1)
        theme = cls.env.ref('base.module_theme_modern_portfolio')
        cls.website.theme_id = theme
        theme._theme_load(cls.website)
        cls.website.company_id.email = 'owner@company.test'
        cls.tag = cls.env['portfolio.project.tag'].create({'name': 'Web Design'})
        cls.published = cls.env['portfolio.project'].create({
            'name': 'Published Project',
            'description': 'Shown on the website',
            'tag_ids': [(6, 0, cls.tag.ids)],
            'is_published': True,
        })
        cls.draft = cls.env['portfolio.project'].create({
            'name': 'Draft Project',
            'is_published': False,
        })

    def test_theme_menus(self):
        """The theme adds its menus to the website that uses it."""
        names = self.website.menu_id.child_id.mapped('name')
        for name in ('About me', 'Project', 'Contact Us'):
            self.assertIn(name, names)

    def test_pages_load(self):
        """Each theme page loads and contains its main section."""
        pages = {
            '/about': 's_portfolio_about',
            '/projects': 's_portfolio_grid',
            '/contactus': 'action="/website/form/"',
        }
        for url, marker in pages.items():
            res = self.url_open(url)
            self.assertEqual(res.status_code, 200, url)
            self.assertIn(marker, res.text, url)

    def test_project_page_visibility(self):
        """Visitors can open published projects but not drafts."""
        self.assertFalse(self.published.website_url.endswith('/'))
        res = self.url_open(self.published.website_url)
        self.assertEqual(res.status_code, 200)
        self.assertIn('Published Project', res.text)
        res = self.url_open(self.draft.website_url)
        self.assertEqual(res.status_code, 404)

    def test_project_page_main_object(self):
        """The website Publish switch acts on the project."""
        self.authenticate('admin', 'admin')
        res = self.url_open(self.published.website_url)
        self.assertIn(f'data-main-object="portfolio.project({self.published.id},)"', res.text)

    def test_portfolio_data_route(self):
        """The grid data route returns only published projects."""
        data = self.make_jsonrpc_request('/theme_modern_portfolio/get_portfolio_data')
        names = [project['name'] for project in data['projects']]
        self.assertIn('Published Project', names)
        self.assertNotIn('Draft Project', names)
        self.assertIn('Web Design', [tag['name'] for tag in data['tags']])

    def _contact_form_values(self):
        """Return the signed recipient values of the forms on /contactus."""
        page = self.url_open('/contactus').text
        self.assertEqual(page.count('data-model_name="mail.mail"'), 2)
        email_to = re.findall(r'name="email_to" value="([^"]*)"', page)
        signature = re.findall(r'<input[^>]*name="website_form_signature"[^>]*>', page)
        signature = [re.search(r'value="([^"]+)"', tag).group(1) for tag in signature]
        self.assertEqual(email_to, ['owner@company.test'] * 2)
        self.assertEqual(len(signature), 2)
        return {'email_to': email_to[0], 'website_form_signature': signature[0]}

    def test_contact_form(self):
        """The forms use Odoo's website form and mail the company."""
        values = self._contact_form_values()
        res = self.url_open('/website/form/mail.mail', data={
            **values,
            'subject': 'Website contact form',
            'name': '<b>Visitor</b>',
            'email_from': 'visitor@example.test',
            'company': 'Acme',
            'discuss': 'Web Design',
            'timeline': 'ASAP',
            'source': 'Google',
            'description': 'Hello',
            'authority': 'Yes',
            'newsletter': 'Yes',
        })
        self.assertEqual(res.status_code, 200)
        mail = self.env['mail.mail'].browse(res.json()['id'])
        self.assertEqual(mail.email_to, 'owner@company.test')
        self.assertEqual(mail.reply_to, 'visitor@example.test')
        for text in ('&lt;b&gt;Visitor&lt;/b&gt;', 'discuss : Web Design', 'timeline : ASAP',
                     'source : Google', 'newsletter : Yes', 'description : Hello'):
            self.assertIn(text, mail.body_html)

    def test_contact_form_recipient_is_signed(self):
        """Visitors can't change who receives the form."""
        values = self._contact_form_values()
        mail_count = self.env['mail.mail'].search_count([])
        res = self.url_open('/website/form/mail.mail', data={
            **values,
            'email_to': 'someone@else.test',
            'name': 'Visitor',
            'email_from': 'visitor@example.test',
        })
        self.assertIn('error', res.json())
        self.assertEqual(self.env['mail.mail'].search_count([]), mail_count)
