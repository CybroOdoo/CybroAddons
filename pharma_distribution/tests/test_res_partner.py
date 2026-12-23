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
"""Tests for res.partner pharmaceutical approval flag and registration navigation."""
from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase


class TestResPartner(TransactionCase):
    """Test suite for res.partner pharmaceutical extensions."""

    def test_partner_approval_flag_protected_for_non_su(self):
        """Verify non-superuser cannot directly set or modify is_pharma_approved_customer."""
        demo_user = self.env.ref('base.user_demo', raise_if_not_found=False)
        if not demo_user:
            demo_user = self.env['res.users'].create({
                'name': 'Pharma Test User',
                'login': 'pharma_test_user_res_partner',
                'email': 'pharma_test_user_res_partner@example.com',
                'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
            })

        PartnerUser = self.env['res.partner'].with_user(demo_user)
        with self.assertRaises(AccessError):
            PartnerUser.create({
                'name': 'Blocked Direct Flag Partner',
                'is_pharma_approved_customer': True,
            })

        partner = self.env['res.partner'].create({'name': 'Valid Partner'})
        with self.assertRaises(AccessError):
            partner.with_user(demo_user).write({'is_pharma_approved_customer': True})

    def test_action_view_pharma_customer(self):
        """Verify action_view_pharma_customer returns False when unlinked and form action when linked."""
        partner = self.env['res.partner'].create({
            'name': 'Linked Pharma Partner',
            'email': 'linked@example.com',
        })
        self.assertFalse(partner.action_view_pharma_customer())

        cust = self.env['customer'].create({
            'name': 'Linked Pharma Partner',
            'customer_type': 'pharmacy',
            'email': 'linked@example.com',
            'partner_id': partner.id,
        })
        partner.sudo().write({'pharma_customer_id': cust.id})
        self.assertEqual(partner.pharma_customer_count, 1)
        action = partner.action_view_pharma_customer()
        self.assertEqual(action['res_model'], 'customer')
        self.assertEqual(action['res_id'], cust.id)

