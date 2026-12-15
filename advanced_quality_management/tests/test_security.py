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
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import AqmCommon


@tagged('post_install', '-at_install', 'aqm')
class TestSecurity(AqmCommon):

    def test_user_sees_only_own_checks_manager_sees_all(self):
        mine = self._create_manual_check(user_id=self.qc_user.id)
        other = self._create_manual_check(user_id=self.qc_user_2.id)
        Check = self.env['quality.check']
        visible = Check.with_user(self.qc_user).search([('id', 'in', (mine | other).ids)])
        self.assertEqual(visible, mine)
        visible = Check.with_user(self.qc_manager).search([('id', 'in', (mine | other).ids)])
        self.assertEqual(visible, mine | other)

    def test_user_cannot_delete_checks_or_edit_points(self):
        check = self._create_manual_check(user_id=self.qc_user.id)
        with self.assertRaises(AccessError):
            check.with_user(self.qc_user).unlink()
        with self.assertRaises(AccessError):
            self.point_receipt.with_user(self.qc_user).title = 'hacked'
        with self.assertRaises(AccessError):
            self.env['quality.team'].with_user(self.qc_user).create({'name': 'rogue team'})

    def test_user_can_run_own_check_end_to_end(self):
        check = self._create_manual_check(user_id=self.qc_user.id)
        check = check.with_user(self.qc_user)
        check.action_start()
        check.action_fail()
        check.action_complete()
        self.assertEqual(check.state, 'completed')
        self.assertTrue(check.alert_id)

    def test_non_quality_user_cannot_read_checks(self):
        check = self._create_manual_check(user_id=self.qc_user.id)
        with self.assertRaises(AccessError):
            check.with_user(self.stock_only_user).read(['name'])
