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
from odoo.fields import Domain
from odoo.http import request


class WebsiteCourses(http.Controller):

    @http.route('/popular_courses/filter', type='jsonrpc', auth='public', website=True)
    def filter_courses(self, tag_id=None):
        """Return the rendered course cards, optionally filtered by tag."""
        domain = Domain(request.env.website.website_domain())
        if tag_id:
            domain &= Domain('tag_ids', 'in', [int(tag_id)])
        courses = request.env['slide.channel'].search(domain, limit=50)
        return request.env['ir.ui.view']._render_template(
            'theme_educational.popular_courses_cards',
            {'courses': courses},
        )
