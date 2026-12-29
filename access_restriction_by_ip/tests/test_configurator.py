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
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged, new_test_user

IPG = 'access_restriction_by_ip.group_ip_configurator'


@tagged('post_install', '-at_install')
class TestConfigurator(TransactionCase):
    def setUp(self):
        super().setUp()
        self.group = self.env.ref(IPG)
        self.admin = self.env.ref('base.user_admin')
        self.boss = new_test_user(self.env, 'boss2', groups='base.group_system')
        self.other = new_test_user(self.env, 'boss3', groups='base.group_system')
        self.erp = new_test_user(self.env, 'erp', groups='base.group_erp_manager')
        self.plain = new_test_user(self.env, 'plain')

    def holders(self):
        return self.env['res.users']._ip_configurators()

    def give(self, user, by):
        user.with_user(by).write({'group_ids': [(4, self.group.id)]})

    def fails(self, error, fn, what=''):
        try:
            with self.assertRaises(error), self.env.cr.savepoint():
                fn()
        except AssertionError:
            holders = self.holders().mapped('login')
            raise AssertionError(f'ALLOWED {what} holders={holders}')
        finally:
            # a real failed request resets the permission caches too
            self.env.transaction.invalidate_ormcache()
            self.env.transaction.invalidate_access_cache()

    def add_ip(self, by, user, ip='10.9.9.9'):
        return self.env['allowed.ips'].with_user(by).create({'user_ip_id': user.id, 'ip_address': ip})

    def test_exactly_one_and_moves(self):
        self.assertEqual(self.holders(), self.admin)
        self.give(self.boss, self.other)  # any system admin may give it
        self.assertEqual(self.holders(), self.boss)
        self.give(self.other, self.other)  # also to themselves
        self.assertEqual(self.holders(), self.other)
        self.group.with_user(self.admin).write({'user_ids': [(4, self.boss.id)]})
        self.assertEqual(self.holders(), self.boss)

    def test_cannot_be_lost(self):
        self.give(self.boss, self.admin)
        system = self.env.ref('base.group_system')
        for i, fn in enumerate((lambda: self.boss.write({'group_ids': [(3, self.group.id)]}),
                   lambda: self.boss.write({'group_ids': [(3, system.id)]}),
                   lambda: self.group.write({'user_ids': [(3, self.boss.id)]}),
                   lambda: system.write({'user_ids': [(3, self.boss.id)]}),
                   lambda: self.boss.write({'active': False}),
                   lambda: self.boss.unlink())):
            self.fails(ValidationError, fn, f'removal #{i}')
        self.assertEqual(self.holders(), self.boss)

    def test_only_admins(self):
        self.fails(ValidationError, lambda: self.give(self.plain, self.admin))
        self.fails(AccessError, lambda: self.give(self.erp, self.erp))
        self.fails(AccessError, lambda: self.give(self.boss, self.erp))
        self.assertEqual(self.holders(), self.admin)

    def test_who_configures(self):
        self.add_ip(self.admin, self.plain)
        self.add_ip(self.admin, self.erp)
        for user in (self.boss, self.erp, self.plain):
            self.fails(AccessError, lambda: self.add_ip(user, self.plain), user.login)
        self.fails(ValidationError, lambda: self.add_ip(self.admin, self.admin))
        self.give(self.boss, self.admin)
        self.add_ip(self.boss, self.plain, '10.9.9.10')
        self.fails(AccessError, lambda: self.add_ip(self.admin, self.plain))
        self.fails(ValidationError, lambda: self.add_ip(self.boss, self.boss))

    def test_duplicate_does_not_take_over(self):
        copy = self.admin.with_user(self.admin).copy({'login': 'admin_copy'})
        self.assertNotIn(self.group, copy.group_ids)
        self.assertEqual(self.holders(), self.admin)
