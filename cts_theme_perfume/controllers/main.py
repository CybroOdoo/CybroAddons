# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies(<https://www.cybrosys.com>)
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
from odoo.tools import formatLang


class ThemePerfume(http.Controller):

    @http.route('/cts_theme_perfume/new_arrivals', type='jsonrpc',
                auth='public', website=True, readonly=True)
    def new_arrivals(self):
        website = request.env.website
        products = request.env['product.template'].search(
            website.sale_product_domain() + [('is_published', '=', True)],
            order='create_date desc', limit=9)
        return [{
            'id': product.id,
            'name': product.name,
            'url': product.website_url,
            'price': formatLang(
                request.env, product._get_combination_info()['price'],
                currency_obj=website.currency_id),
        } for product in products]