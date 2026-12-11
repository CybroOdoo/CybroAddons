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


class ThemeFashion(http.Controller):
    """
    To get data of dynamic snippets
    """
    @http.route('/get_categories', auth='public', type='jsonrpc',
                website=True)
    def get_categories(self):
        """
        Data of categories snippet
        """
        category_ids = request.env.website.sudo().category_ids

        return request.env['ir.qweb']._render('theme_fasion.categories_snippet', {
            'categories': category_ids,
        })

    @http.route('/get_smart_clothing', auth='public', type='jsonrpc',
                website=True)
    def get_smart_clothing(self, **kw):
        """
        Data of smart clothing snippet
        """
        smart_clothing_ids = request.env.website.sudo().smart_clothing_ids
        try:
            index = int(kw.get('current_id', 1)) - 1
        except (TypeError, ValueError):
            index = 0
        if not 0 <= index < len(smart_clothing_ids):
            index = 0
        return request.env['ir.qweb']._render(
            'theme_fasion.smart_clothing_snippet', {
                'categories': smart_clothing_ids,
                'current_category': smart_clothing_ids[index:index + 1],
            })

    @http.route('/get_insta_shopping', auth='public', type='jsonrpc',
                website=True)
    def get_insta_shopping(self):
        """
        Data of insta shopping snippet
        """
        insta_shopping_ids = request.env.website.sudo().insta_shopping_ids
        return request.env['ir.qweb']._render(
            'theme_fasion.insta_shopping_snippet', {'posts': insta_shopping_ids})
