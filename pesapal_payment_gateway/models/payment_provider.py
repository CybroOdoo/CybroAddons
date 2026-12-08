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
from odoo import fields, models

PESAPAL_LIVE_URLS = {
    'token_request_url': 'https://pay.pesapal.com/v3/api/Auth/RequestToken',
    'token_register_url': (
        'https://pay.pesapal.com/v3/api/URLSetup/RegisterIPN'
    ),
    'payment_submit_url': (
        'https://pay.pesapal.com/v3/api/Transactions/SubmitOrderRequest'
    ),
    'payment_status_url': (
        'https://pay.pesapal.com/v3/api/Transactions/'
        'GetTransactionStatus?orderTrackingId='
    ),
}

PESAPAL_TEST_URLS = {
    'token_request_url': (
        'https://cybqa.pesapal.com/pesapalv3/api/Auth/RequestToken'
    ),
    'token_register_url': (
        'https://cybqa.pesapal.com/pesapalv3/api/URLSetup/RegisterIPN'
    ),
    'payment_submit_url': (
        'https://cybqa.pesapal.com/pesapalv3/api/Transactions/'
        'SubmitOrderRequest'
    ),
    'payment_status_url': (
        'https://cybqa.pesapal.com/pesapalv3/api/Transactions/'
        'GetTransactionStatus?orderTrackingId='
    ),
}


class PaymentProvider(models.Model):
    """Inherited class of payment provider to add Pesapal functions."""
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('pesapal', "Pesapal")],
        ondelete={'pesapal': 'set default'},
    )
    pesapal_consumer_key = fields.Char(
        string="Consumer Key",
        help="Pesapal consumer key",
    )
    pesapal_consumer_secret = fields.Char(
        string="Consumer Secret",
        help="Pesapal consumer secret",
    )
    token_request_url = fields.Char(
        string="Token Request URL",
        help="The URL to request the access token",
        default=PESAPAL_TEST_URLS['token_request_url'],
    )
    token_register_url = fields.Char(
        string="IPN Register URL",
        help="The URL to register the IPN notification URL",
        default=PESAPAL_TEST_URLS['token_register_url'],
    )
    payment_submit_url = fields.Char(
        string="Submit Order URL",
        help="URL to submit the payment order request",
        default=PESAPAL_TEST_URLS['payment_submit_url'],
    )
    payment_status_url = fields.Char(
        string="Transaction Status URL",
        help="URL to get the status of the payment order",
        default=PESAPAL_TEST_URLS['payment_status_url'],
    )

    def _pesapal_get_api_url(self, endpoint_key):
        """Return the Pesapal API URL for live or test mode.

        Uses a custom URL if configured on the provider; otherwise selects
        the live or sandbox endpoint based on ``self.state``.
        """
        self.ensure_one()
        configured = self[endpoint_key]
        test_default = PESAPAL_TEST_URLS[endpoint_key]
        live_default = PESAPAL_LIVE_URLS[endpoint_key]
        if configured and configured not in (test_default, live_default):
            return configured
        if self.state == 'enabled':
            return live_default
        return test_default
