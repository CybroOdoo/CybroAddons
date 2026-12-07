# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import http
from odoo.http import request


class WebsiteProduct(http.Controller):
    """
    HTTP Controller class for handling requests related to the website products.
    """

    @http.route('/get_deal_of_the_week', type='jsonrpc', auth='public', website=True)
    def get_deal_of_the_week(self):
        """ Get deal of the week products """
        return request.env['product.template'].sudo().search_read(
            [('deal_check', '=', True), ('website_published', '=', True)],
            ['id', 'display_name', 'list_price', 'website_url'],
            limit=9)

    @http.route('/newsletter_subscription', auth='public', type='jsonrpc', website=True)
    def newsletter_subscription(self, **kw):
        email = (kw.get('email') or '').strip()
        if not email:
            return False
        env = request.env(su=True)
        mailing_list = env.ref('mass_mailing.mailing_list_data')
        if env['mailing.contact'].search([
            ('email', '=', email),
            ('list_ids', 'in', mailing_list.ids)], limit=1):
            return False
        if request.env.user._is_public():
            visitor_sudo = request.env['ir.http']._get_visitor_from_request()
            name = visitor_sudo.display_name if visitor_sudo else "Website Visitor"
        else:
            name = request.env.user.partner_id.name
        env['mailing.contact'].create({
            'name': name,
            'email': email,
            'list_ids': mailing_list.ids,
        })
        return True