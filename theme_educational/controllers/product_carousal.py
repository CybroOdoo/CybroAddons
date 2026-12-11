# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
from odoo import http
from odoo.http import request


class ProductCarousel(http.Controller):

    @http.route('/latest_products', type='jsonrpc', auth='public', website=True)
    def latest_products(self):
        """Return the latest published products for the trending carousel."""
        website = request.env.website
        products = request.env['product.template'].search(
            website.sale_product_domain(),
            order='create_date desc',
            limit=12,
        )
        result = []
        # sudo(): vendor and rating fields are not readable by the public user.
        for product in products.sudo():
            vendor = product.seller_ids[:1].partner_id
            result.append({
                'id': product.id,
                'name': product.name,
                'list_price': product.list_price,
                'rating_last_value': product.rating_last_value,
                'image_url': website.image_url(product, 'image_512'),
                'vendor_name': vendor.name or '',
                'vendor_image_url': website.image_url(vendor, 'avatar_128') if vendor else '',
                'url': product.website_url,
            })
        return {'products': result}
