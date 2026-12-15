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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for res_partner model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestResPartner(TransactionCase):
    """Test cases for res.partner extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parent_partner = cls.env['res.partner'].create({'name': 'Parent Company'})
        cls.child_partner = cls.env['res.partner'].create({
            'name': 'Contact Person',
            'parent_id': cls.parent_partner.id,
        })

    def test_action_view_sale_order(self):
        """Test action_view_sale_order includes child partners and pivot view."""
        action = self.parent_partner.action_view_sale_order()
        self.assertIn('pivot', action['view_mode'])
        self.assertIn(('partner_id', 'in', [self.parent_partner.id, self.child_partner.id]), action['domain'])
        view_types = [view[1] for view in action['views']]
        self.assertIn('pivot', view_types)
