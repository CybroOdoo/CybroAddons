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


class ThemeModernPortfolio(http.Controller):
    """Controller for Theme Modern Portfolio."""

    @http.route('/about', type='http', auth='public', website=True)
    def about_page(self):
        """Render the About Us page."""
        return request.render('theme_modern_portfolio.about_page_template')

    @http.route('/projects', type='http', auth='public', website=True)
    def projects_page(self):
        """Render the Projects listing page."""
        return request.render('theme_modern_portfolio.projects_page_template')

    @http.route('/project/<model("portfolio.project"):project>', type='http', auth='public', website=True)
    def project_details_page(self, project):
        """Render the Project detail page."""
        return request.render('theme_modern_portfolio.project_detail_content', {
            'project': project,
            'main_object': project,
        })

    @http.route('/theme_modern_portfolio/get_portfolio_data', type='jsonrpc', auth='public', website=True)
    def get_portfolio_data(self):
        """Returns the project details and tags for dynamic snippets"""
        tags = request.env['portfolio.project.tag'].search([])
        projects = request.env['portfolio.project'].search([('is_published', '=', True)], limit=12)
        return {
            'tags': [{'id': t.id, 'name': t.name} for t in tags],
            'projects': [{
                'id': p.id,
                'name': p.name,
                'description': p.description or '',
                'website_url': p.website_url or '#',
                'image_url': f"/web/image/portfolio.project/{p.id}/image_1920",
                'tag_ids': p.tag_ids.ids
            } for p in projects]
        }
