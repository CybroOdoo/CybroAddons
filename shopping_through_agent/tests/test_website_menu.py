# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestWebsiteMenu(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_portal = cls.env.ref('base.group_portal')
        cls.agent_user = cls.env['res.users'].with_context(
            no_reset_password=True,
        ).create({
            'name': 'Shopping Agent User',
            'login': 'shopping.agent.user',
            'email': 'shopping.agent.user@example.com',
            'group_ids': [Command.set([group_portal.id])],
        })
        cls.agent_user.partner_id.is_agent = True
        cls.regular_user = cls.env['res.users'].with_context(
            no_reset_password=True,
        ).create({
            'name': 'Shopping Regular User',
            'login': 'shopping.regular.user',
            'email': 'shopping.regular.user@example.com',
            'group_ids': [Command.set([group_portal.id])],
        })
        cls.agent_menu = cls.env.ref('shopping_through_agent.agent_shop_menu')
        cls.unpublished_page = cls.env['website.page'].create({
            'name': 'Agent Unpublished Page',
            'url': '/agent-unpublished-page',
            'type': 'qweb',
            'arch': '<div>Unpublished</div>',
            'is_published': False,
        })
        cls.page_menu = cls.env['website.menu'].create({
            'name': 'Unpublished Page Menu',
            'url': '/agent-unpublished-page',
            'page_id': cls.unpublished_page.id,
            'parent_id': cls.env.ref('website.main_menu').id,
        })

    def _is_visible(self, menu, user):
        menu = menu.with_user(user)
        menu.invalidate_recordset(['is_visible'])
        return menu.is_visible

    def test_agent_shop_menu_hidden_for_regular_users(self):
        self.assertFalse(self._is_visible(self.agent_menu, self.regular_user))

    def test_agent_shop_menu_visible_for_agents(self):
        self.assertTrue(self._is_visible(self.agent_menu, self.agent_user))

    def test_other_menus_keep_core_visibility(self):
        """Menus of unpublished pages stay hidden from website visitors."""
        self.assertFalse(self._is_visible(self.page_menu, self.agent_user))
        self.assertFalse(self._is_visible(self.page_menu, self.regular_user))
