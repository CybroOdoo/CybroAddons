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
class TestResConfigSettings(TestConsignmentCommon):

    def test_settings_domain_and_defaults(self):
        """Test default config methods and default locations."""
        # Test settings domain
        self.assertEqual(self.env['sale.consignment']._settings_domain(), True)

        # Test default destination
        self.assertEqual(self.env['sale.consignment']._default_destination(), self.location_dest.id)
