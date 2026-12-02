# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author:  Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged('post_install', '-at_install')
class TestPrestashopSecurity(TransactionCase):
    """The instances hold API keys, so they must not be open to everyone."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connector = cls.env['prestashop.connector'].create({
            'name': 'Secure Shop',
            'api_url': 'https://secure.prestashop.com',
            'api_key': 'SECRETKEY',
        })
        cls.internal_user = new_test_user(
            cls.env, login='presta_internal', groups='base.group_user')
        cls.manager = new_test_user(
            cls.env, login='presta_manager',
            groups='base.group_user,'
                   'prestashop_store_connector.group_prestashop_manager')

    def test_internal_user_cannot_read_api_key(self):
        with self.assertRaises(AccessError):
            self.connector.with_user(self.internal_user).read(['api_key'])

    def test_internal_user_cannot_create_instance(self):
        with self.assertRaises(AccessError):
            self.env['prestashop.connector'].with_user(
                self.internal_user).create({
                    'name': 'Rogue',
                    'api_url': 'https://rogue.example.com',
                    'api_key': 'KEY',
                })

    def test_manager_can_manage_instances(self):
        connector = self.connector.with_user(self.manager)
        self.assertEqual(connector.api_key, 'SECRETKEY')
        connector.write({'name': 'Renamed'})
        self.assertEqual(connector.name, 'Renamed')

    def test_settings_administrators_are_managers(self):
        admin_group = self.env.ref('base.group_system')
        manager_group = self.env.ref(
            'prestashop_store_connector.group_prestashop_manager')
        self.assertIn(manager_group, admin_group.implied_ids)
