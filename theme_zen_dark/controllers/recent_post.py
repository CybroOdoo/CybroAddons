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
from odoo import fields, http
from odoo.fields import Domain
from odoo.http import request
from odoo.addons.website_blog.controllers.main import WebsiteBlog


class WebsiteBlogInherit(WebsiteBlog):
    """Add the latest published posts to the native blog page context."""

    def _get_recent_posts(self):
        domain = (
            Domain('website_published', '=', True)
            & (Domain('published_date', '=', False)
               | Domain('published_date', '<=', fields.Datetime.now()))
            & Domain(request.env.website.website_domain())
        )
        return request.env['blog.post'].search(
            domain, limit=3, order='published_date desc, id desc',
        )

    @http.route()
    def blog(self, blog=None, tag=None, page=1, search=None, **opt):
        """Preserve Odoo's routes and response while adding recent posts."""
        response = super().blog(blog=blog, tag=tag, page=page, search=search, **opt)
        if getattr(response, 'qcontext', None) is not None:
            response.qcontext['posts_recent'] = self._get_recent_posts()
        return response

    @http.route()
    def blog_post(self, blog, blog_post, tag_id=None, page=1, enable_editor=None, **post):
        """Use Odoo's canonical post routes, including redirect handling."""
        response = super().blog_post(
            blog, blog_post, tag_id=tag_id, page=page,
            enable_editor=enable_editor, **post,
        )
        if getattr(response, 'qcontext', None) is not None:
            response.qcontext['posts_recent'] = self._get_recent_posts()
        return response
