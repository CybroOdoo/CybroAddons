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
from odoo import http, fields
from odoo.tools import format_amount, format_date
from odoo.http import request


class MainProduct(http.Controller):
    """Class MainProduct with function get_main_product to fetch
    main product and return to corresponding template"""
    @http.route('/get_main_product', auth="public", type='jsonrpc',
                website=True)
    def get_main_product(self):
        """Function returns the main products values to the
        product_section snippet"""
        products = request.env['product.template'].search(
            fields.Domain(request.env.website.sale_product_domain())
            & fields.Domain([('website_published', '=', True)]),
            order='create_date asc', limit=8,
        )
        prices = products._get_sales_prices(
            request.pricelist, request.fiscal_position, request.env.website,
        )
        return [{
            'id': product.id,
            'display_name': product.display_name,
            'website_url': product.website_url,
            'price': format_amount(
                request.env, prices[product.id]['price_reduce'],
                request.env.website.currency_id,
            ) if not (
                not prices[product.id]['price_reduce']
                and request.env.website.prevent_sale
                and request.env.website._prevent_product_sale(product, True)
            ) else False,
        } for product in products]


class WebsiteBlog(http.Controller):
    """Class WebsiteBlog with function get_blog_post to fetch
       main blog and return to corresponding template"""
    @http.route('/get_blog_post', auth="public", type='jsonrpc',
                website=True)
    def get_blog_post(self):
        """Function returns the value of latest blog to
        the snippet od template id latest_blog"""
        posts = request.env['blog.post'].search_read(
            fields.Domain([
                ('website_published', '=', True),
                ('published_date', '<=', fields.Datetime.now()),
            ]) & fields.Domain(request.env.website.website_domain()),
            fields=['name', 'published_date', 'website_url'],
            order='published_date desc', limit=4,
        )
        for post in posts:
            post['published_date_label'] = format_date(
                request.env, fields.Datetime.to_datetime(post['published_date']).date(),
                date_format='MMM dd yyyy',
            ) if post['published_date'] else ''
        return posts


class WebsiteContactUs(http.Controller):
    """Class WebsiteContactUs to with defined route to render contact us
    thanks template when successful contact is created"""
    @http.route('/contactus-thank-you', type="http", website=True,
                auth='public')
    def create_contact_us(self, **kw):
        """this function related to the above controller renders the template
        contactus_thanks after successful submission of contact us form"""
        return request.render("website.contactus_thanks", {})
