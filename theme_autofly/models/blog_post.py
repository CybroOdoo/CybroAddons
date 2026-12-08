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
import json
import re

from odoo import api, fields, models

COVER_URL = re.compile(r"""url\(\s*['"]?([^'")]+)""")


class BlogPost(models.Model):
    """Expose the cover image of a blog post as a plain URL."""
    _inherit = 'blog.post'

    autofly_cover_url = fields.Char(
        string="Cover Image URL", compute='_compute_autofly_cover_url',
        help="URL of the post cover image, used on the blog cards.")

    @api.depends('cover_properties')
    def _compute_autofly_cover_url(self):
        for post in self:
            try:
                background = json.loads(
                    post.cover_properties or '{}').get('background-image')
            except (ValueError, AttributeError):
                background = None
            match = COVER_URL.search(background or '')
            post.autofly_cover_url = (
                match.group(1).strip() if match else False)
