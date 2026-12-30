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

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.theme_reflect.controllers.theme_reflect import (
    ReflectWebsiteSale,
)
from odoo.tests import tagged

from .common import ReflectCommon


@tagged('post_install', '-at_install')
class TestPaymentConfirmationValues(ReflectCommon):

    def test_cart_is_hidden_on_confirmation(self):
        order = self.env['sale.order'].create({
            'partner_id': self.env.user.partner_id.id,
            'website_id': self.website.id,
        })
        with MockRequest(self.env, website=self.website):
            values = ReflectWebsiteSale()._prepare_shop_payment_confirmation_values(order)
        self.assertTrue(values['hide_cart'])
        self.assertEqual(values['order'], order)
