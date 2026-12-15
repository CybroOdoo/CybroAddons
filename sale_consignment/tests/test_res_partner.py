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
from odoo.tests.common import tagged
from .common import TestConsignmentCommon


@tagged('post_install', '-at_install')
class TestResPartner(TestConsignmentCommon):

    def test_partner_consignment_field(self):
        """Test default partner is_consignment configurations."""
        self.assertTrue(self.partner_consignment.is_consignment)
        self.assertFalse(self.partner_normal.is_consignment)

        # Test condition check computation on consignment
        consignment = self.env['sale.consignment'].new({
            'partner_id': self.partner_consignment.id,
        })
        self.assertTrue(consignment.customer_domain)
