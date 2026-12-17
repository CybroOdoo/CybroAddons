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
from odoo import http
from odoo.http import request
from odoo.addons.website_sale.controllers.main import WebsiteSale


class WebsiteCountry(http.Controller):
    """Manage country selection for individual website visitors."""

    @http.route(
        '/website/countries',
        type='jsonrpc',
        auth='public',
        website=True,
    )
    def website_countries(self, country_id=None):
        """
            Store the country picked in the header for the current visitor
            and return the re-rendered country selection menu.
        """
        website = request.website.sudo()
        if country_id is not None:
            try:
                country_id = int(country_id)
            except (ValueError, TypeError):
                return False
            country = request.env['res.country'].sudo().browse(
                country_id).exists()
            if not country or country not in website.country_ids:
                return False
            # Store the selection per visitor, not on the website.
            request.session['website_restrict_country_id'] = country.id
        return request.env['ir.ui.view']._render_template(
            'website_restrict_country.country_selection',
            {'website': request.website},
        )


class WebsiteCountryRestriction(WebsiteSale):
    """Enforce website country restrictions during checkout."""

    def _is_order_country_allowed(self, order):
        """Check whether the order's delivery country is allowed."""
        selected_country = request.website._get_restrict_country()
        if not selected_country:
            return False
        shipping_country = order.partner_shipping_id.country_id
        # An address without a country has not been completed yet.
        if not shipping_country:
            return True
        return shipping_country == selected_country

    @http.route()
    def shop_checkout(self, try_skip_step=None, **query_params):
        """Send the visitor back to the cart if it has restricted products."""
        order = request.cart
        if order and order._has_country_restricted_products():
            return request.redirect('/shop/cart')
        return super().shop_checkout(
            try_skip_step=try_skip_step,
            **query_params,
        )

    @http.route()
    def shop_payment(self, **query_params):
        """Validate the cart products and delivery country before payment."""
        order = request.cart
        if order and order._has_country_restricted_products():
            return request.redirect('/shop/cart')
        if order and not self._is_order_country_allowed(order):
            # The checkout page lets the visitor pick another address.
            return request.redirect('/shop/checkout')
        return super().shop_payment(**query_params)
