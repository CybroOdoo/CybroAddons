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

"""Browser tests for the Service Charge button of the Point of Sale."""
from odoo.addons.point_of_sale.tests.test_frontend import (
    TestPointOfSaleHttpCommon,
)
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestServiceChargeTour(TestPointOfSaleHttpCommon):
    """Test the service charge button and the price of the charge line."""

    @classmethod
    def setUpClass(cls):
        """Enable service charges and create a product without taxes."""
        super().setUpClass()
        cls.env['product.product'].create({
            'name': 'Charge Test Item',
            'list_price': 100.0,
            'taxes_id': False,
            'available_in_pos': True,
        })
        cls.main_pos_config.write({
            'is_service_charges': True,
            'service_charge': 10.0,
            'service_product_id': cls.env.ref(
                'service_charges_pos.product_product_service_charge').id,
        })

    def test_percentage_service_charge(self):
        """A percentage charge is computed, replaced and capped."""
        self.main_pos_config.service_charge_type = 'percentage'
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour('service_charge_percentage_tour')

    def test_amount_service_charge(self):
        """A fixed amount charge is added as entered."""
        self.main_pos_config.service_charge_type = 'amount'
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour('service_charge_amount_tour')
