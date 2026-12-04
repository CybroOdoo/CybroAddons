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


class ZenDarkWebsite(http.Controller):
    """Render the Zen Dark corporate pages."""
    @http.route(['/about_theme_zen_dark'], type='http', auth='public', website=True)
    def zen_about_page(self, **kwargs):
        return request.render('theme_zen_dark.zen_dark_about_page', {})

    @http.route(['/services_theme_zen_dark'], type='http', auth='public', website=True)
    def zen_services_page(self, **kwargs):
        return request.render('theme_zen_dark.zen_dark_services_page', {})

    @http.route(['/portfolio_theme_zen_dark'], type='http', auth='public', website=True)
    def zen_portfolio_page(self, **kwargs):
        return request.render('theme_zen_dark.zen_dark_portfolio_page', {})
