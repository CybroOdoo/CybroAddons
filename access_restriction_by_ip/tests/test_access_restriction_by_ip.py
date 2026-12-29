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
from odoo.tests.common import TransactionCase, tagged, new_test_user


@tagged('post_install', '-at_install')
class TestAllowedIps(TransactionCase):
    """Constraints of the allowed IP records."""

    def setUp(self):
        super().setUp()
        self.user_unrestricted = new_test_user(self.env, 'unrestricted_user')
        self.user_restricted = new_test_user(self.env, 'restricted_user')
        self.env['allowed.ips'].create({
            'user_ip_id': self.user_restricted.id,
            'ip_address': '192.168.1.100'})

    def test_ip_address_validation(self):
        """Only valid IPv4 / IPv6 addresses can be saved."""
        from odoo.exceptions import ValidationError
        from odoo.tools import mute_logger
        for valid in ('192.168.0.1', '2001:db8::1'):
            self.env['allowed.ips'].create({'user_ip_id': self.user_unrestricted.id, 'ip_address': valid})
        for invalid in ('not-an-ip', '999.1.1.1', '1.2.3'):
            with self.assertRaises(ValidationError):
                self.env['allowed.ips'].create({'user_ip_id': self.user_unrestricted.id, 'ip_address': invalid})
        with mute_logger('odoo.sql_db'), self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['allowed.ips'].create({'user_ip_id': self.user_unrestricted.id, 'ip_address': False})

    def test_duplicate_ip_and_cascade_delete(self):
        """An IP can be listed once per user and goes away with its user."""
        from odoo.tools import mute_logger
        with mute_logger('odoo.sql_db'), self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['allowed.ips'].create({'user_ip_id': self.user_restricted.id, 'ip_address': '192.168.1.100'})
        ip_ids = self.user_restricted.allowed_ip_ids.ids
        self.user_restricted.unlink()
        self.assertFalse(self.env['allowed.ips'].browse(ip_ids).exists())
