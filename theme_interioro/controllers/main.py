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
from werkzeug.exceptions import NotFound

from odoo import http
from odoo.http import request


class InterioroWebsite(http.Controller):
    """
    Controller for Interioro theme custom pages.
    """

    @http.route('/about', website=True, type='http', auth='public')
    def about(self, **kw):
        return request.render('theme_interioro.about_page')

    @http.route('/products', website=True, type='http', auth='public')
    def products(self, **kw):
        products = request.env['interioro.product'].search(
            [('is_published', '=', True)])
        return request.render('theme_interioro.products_page', {'products': products})

    @http.route('/products/<string:slug>', website=True, type='http', auth='public')
    def product_detail(self, slug, **kw):
        product = request.env['interioro.product'].search(
            [('slug', '=', slug), ('is_published', '=', True)], limit=1)
        if not product:
            raise NotFound()
        return request.render('theme_interioro.product_detail_page', {'product': product})

    @http.route('/services', website=True, type='http', auth='public')
    def services(self, **kw):
        services = request.env['interioro.service'].search(
            [('is_published', '=', True)])
        return request.render('theme_interioro.services_page', {'services': services})

    @http.route('/services/<string:slug>', website=True, type='http', auth='public')
    def service_detail(self, slug, **kw):
        service = request.env['interioro.service'].search(
            [('slug', '=', slug), ('is_published', '=', True)], limit=1)
        if not service:
            raise NotFound()
        return request.render('theme_interioro.service_detail_page', {'service': service})
