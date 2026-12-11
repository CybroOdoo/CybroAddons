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


class AwardsCarousel(http.Controller):

    @http.route('/awards_stuff', type='jsonrpc', auth='public', website=True)
    def awards_stuff(self):
        """Return the data displayed in the Awards'N Stuff carousel."""
        awards = request.env['res.partner'].sudo().search([], limit=6)
        return {
            'awards': [{
                'id': award.id,
                'name': award.name,
                'image_url': request.env.website.image_url(award, 'avatar_256'),
                'url': award.website_url or '#',
            } for award in awards],
        }
