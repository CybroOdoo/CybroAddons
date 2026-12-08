# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (odoo@cybrosys.com)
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
from odoo.addons.payment.tests.common import PaymentCommon


class PesapalCommon(PaymentCommon):
    """Common setup for Pesapal payment gateway tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pesapal = cls._prepare_provider('pesapal', update_values={
            'pesapal_consumer_key': 'test_consumer_key',
            'pesapal_consumer_secret': 'test_consumer_secret',
        })
        cls.provider = cls.pesapal
        cls.payment_method = cls.env.ref(
            'pesapal_payment_gateway.payment_method_pesapal'
        )
        cls.payment_method_id = cls.payment_method.id
        cls.payment_method_code = cls.payment_method.code
