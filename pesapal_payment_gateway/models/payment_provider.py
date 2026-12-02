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
from odoo import fields, models


class PaymentProvider(models.Model):
    """Inherit payment.provider to add Pesapal payment provider integration."""
    _inherit = 'payment.provider'

    code = fields.Selection(
        selection_add=[('pesapal', "Pesapal")],
        ondelete={'pesapal': 'set default'},
    )
    pesapal_consumer_key = fields.Char(
        string="Consumer Key",
        help="The Pesapal consumer key.",
    )
    pesapal_consumer_secret = fields.Char(
        string="Consumer Secret",
        help="The Pesapal consumer secret.",
    )
    token_request_url = fields.Char(
        string="Token Request URL",
        help="The URL to request the access token.",
        default='https://cybqa.pesapal.com/pesapalv3/api/Auth/RequestToken',
    )
    token_register_url = fields.Char(
        string="IPN Register URL",
        help="The URL to register the IPN notification URL.",
        default='https://cybqa.pesapal.com/pesapalv3/api/URLSetup/RegisterIPN',
    )
    payment_submit_url = fields.Char(
        string="Submit Order URL",
        help="The URL to submit the payment order request.",
        default='https://cybqa.pesapal.com/pesapalv3/api/Transactions/SubmitOrderRequest',
    )
    payment_status_url = fields.Char(
        string="Transaction Status URL",
        help="The URL to get the status of the payment order.",
        default='https://cybqa.pesapal.com/pesapalv3/api/Transactions/GetTransactionStatus?orderTrackingId=',
    )
    pesapal_ipn_id = fields.Char(
        string="Pesapal IPN ID",
        help="The registered IPN notification ID in Pesapal.",
        copy=False,
    )
    pesapal_ipn_url = fields.Char(
        string="IPN Webhook URL",
        help="The public webhook URL registered with Pesapal for IPN notifications.",
        copy=False,
    )

    def write(self, vals):
        """Reset cached IPN metadata when Pesapal credentials or endpoints change."""
        ipn_reset_fields = {
            'pesapal_consumer_key',
            'pesapal_consumer_secret',
            'token_request_url',
            'token_register_url',
            'is_live',
        }
        if ipn_reset_fields.intersection(vals) and any(
            provider.code == 'pesapal' for provider in self
        ):
            vals = dict(vals, pesapal_ipn_id=False, pesapal_ipn_url=False)
        return super().write(vals)

    def _get_default_payment_method_codes(self):
        """Override of `payment` to return the default payment method codes."""
        self.ensure_one()
        if self.code != 'pesapal':
            return super()._get_default_payment_method_codes()
        return {'pesapal'}
