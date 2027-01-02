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
from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user


class AccessStudioCase(TransactionCase):
    """A user who may do everything on contacts, and a helper to restrict them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, login='access_studio_user',
            groups='base.group_user,base.group_partner_manager,base.group_allow_export')
        cls.other_user = new_test_user(
            cls.env, login='access_studio_other', groups='base.group_user,base.group_partner_manager')
        cls.partner = cls.env['res.partner'].create({'name': 'Target', 'ref': 'SECRET', 'function': 'Buyer'})
        cls.Partner = cls.env['res.partner'].with_user(cls.user)
        cls.target = cls.partner.with_user(cls.user)

    def setUp(self):
        super().setUp()
        # for some models Odoo runs sub-record commands as the user who started
        # the transaction: here the superuser, in a real request the user
        self.patch(self.env.transaction, 'default_env', self.target.env)

    @classmethod
    def profile(cls, **vals):
        return cls.env['access.studio.profile'].create({
            'name': 'Restricted', 'user_ids': [Command.set(cls.user.ids)], **vals})

    @classmethod
    def model_rule(cls, model='res.partner', **vals):
        return [Command.create({'model_id': cls.env['ir.model']._get_id(model), **vals})]

    @classmethod
    def record_rule(cls, domain, model='res.partner', **vals):
        return [Command.create({'model_id': cls.env['ir.model']._get_id(model), 'domain': domain, **vals})]

    @classmethod
    def field_rule(cls, field, access='hidden', model='res.partner'):
        return [Command.create({
            'model_id': cls.env['ir.model']._get_id(model),
            'field_id': cls.env['ir.model.fields']._get(model, field).id,
            'access': access})]
