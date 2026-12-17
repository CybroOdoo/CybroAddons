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


class WebsiteForm(http.Controller):
    @staticmethod
    def _parse_int(value, default=None):
        """Safely parse an integer from form input, returning default on invalid values."""
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @http.route(['/call_for_price/submit'], type='http',
                auth="public", website=True, methods=['POST'])
    def call_for_price(self, **post):
        """Store call for price queries submitted from the website form."""
        quantity = self._parse_int(post.get('quantity'), default=1)
        vals = {
            'first_name': post.get('first_name'),
            'last_name': post.get('last_name'),
            'email': post.get('email'),
            'phone': post.get('phone'),
            'quantity': quantity if quantity > 0 else 1,
            'message': post.get('message'),
        }
        product_id = self._parse_int(post.get('product_id'))
        if product_id:
            vals['product_id'] = product_id

        record = request.env['call.price'].sudo().create(vals)
        if record:
            return request.render("website.contactus_thanks")
