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
import threading
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged, new_test_user


@tagged('post_install', '-at_install')
class TestUnknownAddress(TransactionCase):
    def test_http_thread_without_address(self):
        """An HTTP call whose address was not kept must not skip the check."""
        user = new_test_user(self.env, 'nokept')
        Users = self.env['res.users']
        self.env['allowed.ips'].create({'user_ip_id': user.id, 'ip_address': '127.0.0.1'})
        thread = threading.current_thread()
        with patch.object(thread, 'url', 'http://x/xmlrpc/2/object', create=True):
            self.assertFalse(Users._is_ip_allowed(user.id))
            self.assertTrue(Users._is_ip_allowed(self.env.ref('base.user_admin').id))
