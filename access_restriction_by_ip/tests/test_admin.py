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
from odoo.tests import HttpCase, tagged, new_test_user

IPG = 'access_restriction_by_ip.group_ip_configurator'


@tagged('post_install', '-at_install')
class TestOnlyConfiguratorExempt(HttpCase):
    def test_other_admin_restricted_configurator_exempt(self):
        user = new_test_user(self.env, 'boss', password='boss_pass_123456', groups='base.group_system')
        self.env['allowed.ips'].create({'user_ip_id': user.id, 'ip_address': '10.9.9.9'})
        self.env.flush_all()
        common, args = self.xmlrpc_common, (self.env.cr.dbname, 'boss', 'boss_pass_123456', {})
        self.assertFalse(user.is_ip_configurator)
        self.assertFalse(common.authenticate(*args), 'other administrators are restricted')
        user.write({'group_ids': [(4, self.env.ref(IPG).id)]})
        self.env.flush_all()
        self.assertTrue(user.is_ip_configurator)
        self.assertFalse(self.env.ref('base.user_admin').is_ip_configurator)
        self.assertEqual(common.authenticate(*args), user.id)
