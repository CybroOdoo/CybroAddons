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
from odoo import models


class SaleOrder(models.Model):
    """
        Inherit sale.order to find the cart products that are not available
        in the country the visitor selected on the website.
    """
    _inherit = 'sale.order'

    def _get_country_restricted_products(self):
        """
            Return the product templates in the cart that are not available in
            the country currently selected on the website.
        """
        self.ensure_one()
        country = self.website_id._get_restrict_country() \
            if self.website_id else self.env['res.country']
        restricted = self.env['product.template']
        for line in self.order_line:
            template = line.product_id.product_tmpl_id
            if template.country_availability != 'selected':
                continue
            allowed_countries = template.country_selection_ids.mapped(
                'country_id')
            if country not in allowed_countries:
                restricted |= template
        return restricted

    def _has_country_restricted_products(self):
        """
            Return True when the cart contains at least one product that is
            not available in the selected country, so the order must not be
            checked out or paid.
        """
        self.ensure_one()
        return bool(self._get_country_restricted_products())

    def _allow_express_checkout(self):
        """
            Hide the express checkout buttons (e.g. "Pay with ...") when the
            cart contains products restricted in the selected country.
        """
        if self._has_country_restricted_products():
            return False
        return super()._allow_express_checkout()
