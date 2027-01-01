# -*- coding: utf-8 -*-
from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _is_anonymous_cart(self):
        """A cart still owned by the website's public partner is a guest
        cart: the one page checkout shows the guest address form for it."""
        self.ensure_one()
        public_partner = self.website_id.user_id.sudo().partner_id
        if public_partner and self.partner_id == public_partner:
            return True
        return super()._is_anonymous_cart()
