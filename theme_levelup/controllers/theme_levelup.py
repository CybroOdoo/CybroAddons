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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import http
from odoo.http import request


class MenuController(http.Controller):
    """This controller will be used to redirect to the
    mentioned pages by clicking the menus."""

    @http.route('/about', website=True, type='http', auth='public')
    def about_page(self):
        """This router will be redirected to the about page."""
        return request.render('theme_levelup.about_page')

    @http.route('/portfolio', website=True, type='http', auth='public')
    def portfolio_page(self):
        """This router will be redirected to the portfolio page."""
        return request.render('theme_levelup.portfolio_page')

    @http.route('/team', website=True, type='http', auth='public')
    def team_page(self):
        """This router will be redirected to the team page."""
        return request.render('theme_levelup.team_page')

    @http.route('/service', website=True, type='http', auth='public')
    def service_page(self):
        """This router will be redirected to the service page."""
        return request.render('theme_levelup.service_page')

    @http.route('/blog_snippet', auth="public", type='jsonrpc', website=True)
    def latest_blog(self):
        """This router will be redirected to the blog page."""
        return request.env['blog.post'].search_read(
            request.env.website.website_domain() + [('website_published', '=', True)],
            fields=['name', 'website_url', 'teaser', 'published_date'],
            limit=3,
            order='published_date desc, id desc',
        )
