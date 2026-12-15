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
"""Test suite for res_users model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestResUsers(TransactionCase):
    """Test cases for res.users extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].create({
            'name': 'Discount Controlled User',
            'login': 'discount_user@test.com',
            'email': 'discount_user@test.com',
            'discount_control': True,
            'allow_discount': 15.0,
        })

    def test_user_discount_fields(self):
        """Test discount_control and allow_discount fields persistence."""
        self.assertTrue(self.user.discount_control)
        self.assertEqual(self.user.allow_discount, 15.0)

        self.user.discount_control = False
        self.user.allow_discount = 0.0
        self.assertFalse(self.user.discount_control)
        self.assertEqual(self.user.allow_discount, 0.0)
