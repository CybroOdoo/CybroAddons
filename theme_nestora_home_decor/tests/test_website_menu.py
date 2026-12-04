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
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.http_routing.tests.common import MockRequest


@tagged('post_install', '-at_install')
class TestWebsiteMenu(TransactionCase):
    """Test that the Journal menu is active on the blog pages."""

    def setUp(self):
        """Create a website with a menu copied from the Journal template."""
        super().setUp()
        self.website = self.env['website'].create({'name': 'Nestora Menu'})
        self.journal_template = self.env.ref(
            'theme_nestora_home_decor.menu_journal')
        self.menu = self.env['website.menu'].create({
            'name': 'Journal',
            'url': '/blog',
            'website_id': self.website.id,
            'parent_id': self.website.menu_id.id,
            'theme_template_id': self.journal_template.id,
        })

    def test_active_on_blog_pages(self):
        """The Journal menu is active on a blog post page."""
        with MockRequest(
                self.env, website=self.website, path='/blog/nestora-1/post-1'):
            self.assertTrue(self.menu._is_active())

    def test_not_forced_elsewhere(self):
        """Outside the blog the standard behaviour applies."""
        parent = 'odoo.addons.website.models.website_menu.WebsiteMenu._is_active'
        with MockRequest(self.env, website=self.website, path='/shop'), \
                patch(parent, return_value=False) as standard:
            self.assertFalse(self.menu._is_active())
        standard.assert_called_once()
