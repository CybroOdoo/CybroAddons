# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import DivaCommon


@tagged('post_install', '-at_install', 'theme_diva')
class TestAccessRights(DivaCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.internal = cls.env['res.users'].create({
            'name': 'Diva Internal', 'login': 'diva_internal',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        cls.portal = cls.env['res.users'].create({
            'name': 'Diva Portal', 'login': 'diva_portal',
            'group_ids': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

    def test_internal_can_crud_popular_products(self):
        rec = self.env['popular.products'].with_user(self.internal).create(
            {'name': 'X'})
        rec.write({'name': 'Y'})
        rec.unlink()

    def test_internal_cannot_delete_featured(self):
        rec = self.env['product.featured'].with_user(self.internal).create(
            {'name': 'X'})
        with self.assertRaises(AccessError):
            rec.unlink()

    def test_portal_cannot_read_popular_products(self):
        with self.assertRaises(AccessError):
            self.env['popular.products'].with_user(self.portal).search([])
