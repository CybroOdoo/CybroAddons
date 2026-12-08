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
from odoo.exceptions import UserError
from odoo.http import request, route

from odoo.addons.website_sale_wishlist.controllers.main import WebsiteSaleWishlist


class ArqoraWishlist(WebsiteSaleWishlist):
    """Keep the products sold on quotation out of the wishlist."""

    @route()
    def add_to_wishlist(self, product_id, **kw):
        """Refuse a product marked Request a Quote.

        :param int product_id: the product.product to add.
        :raise UserError: when the product is sold on quotation only.
        """
        product = request.env['product.product'].browse(product_id).exists()
        if product.quote_only:
            raise UserError(request.env._(
                'This product is sold on quotation. Please request a quote.'))
        return super().add_to_wishlist(product_id, **kw)
