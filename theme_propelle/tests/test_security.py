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
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPropelleSecurity(TransactionCase):
    """Test who can read and change the listings and projects."""

    @classmethod
    def setUpClass(cls):
        """Create a published and a hidden record of each kind, and users."""
        super().setUpClass()
        city = cls.env['propelle.city'].create({'name': 'Secureville'})
        cls.properties = cls.env['propelle.property'].create([{
            'name': 'Secured {}'.format(published), 'city_id': city.id,
            'is_published': published,
        } for published in (True, False)])
        cls.projects = cls.env['propelle.project'].create([{
            'name': 'Secured {}'.format(published), 'location': 'X, Y',
            'is_published': published,
        } for published in (True, False)])
        cls.public = cls.env.ref('base.public_user')
        cls.portal = new_test_user(
            cls.env, login='pp_portal', groups='base.group_portal')
        cls.employee = new_test_user(
            cls.env, login='pp_employee', groups='base.group_user')

    def test_visitors_read_published_only(self):
        """Visitors and portal users never see unpublished records."""
        for user in (self.public, self.portal):
            for records in (self.properties, self.projects):
                with self.subTest(user=user.login, model=records._name):
                    found = records.with_user(user).search(
                        [('id', 'in', records.ids)])
                    self.assertEqual(found.ids, records[0].ids)
                    with self.assertRaises(AccessError):
                        records[1].with_user(user).read(['name'])
                    with self.assertRaises(AccessError):
                        records[0].with_user(user).write({'name': 'No'})

    def test_employees_read_everything_but_cannot_write(self):
        """Internal users read all records and change none."""
        for records in (self.properties, self.projects):
            found = records.with_user(self.employee).search(
                [('id', 'in', records.ids)])
            self.assertEqual(len(found), 2)
            with self.assertRaises(AccessError):
                records[0].with_user(self.employee).write({'name': 'No'})
