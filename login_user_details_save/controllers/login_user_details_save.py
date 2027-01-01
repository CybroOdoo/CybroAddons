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
from odoo.addons.web.controllers.home import Home as Home
from odoo.addons.web.controllers.session import Session


class SessionWebsite(Session):
    """Extended session controller for website-related operations"""

    @http.route('/web/session/logout_popup', type='http', auth="user",
                website=True)
    def logout_popup(self):
        """Render the logout popup template.
        Sets X-Frame-Options and CSP headers to allow embedding in the
        Website Builder iframe (Odoo's middleware sets DENY by default).
        """
        uid = request.env.uid
        login_details = request.env['logout.popup'].search(
            [('user_id', '=', uid)], limit=1)
        values = {
            'login_details': login_details.save_details if login_details
            else False
        }
        response = request.render(
            'login_user_details_save.logout_popup_template', values)
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Content-Security-Policy'] = "frame-ancestors 'self'"
        return response

    @http.route('/web/session/save_logout', type='http', auth="user",
                website=True, methods=['POST'])
    def save_logout_details(self, **post):
        """Save user details when 'save login details' checkbox is checked"""
        uid = request.env.uid
        login_name = request.env.user.login
        logout_details_obj = request.env['logout.popup']
        record = logout_details_obj.search(
            [('user_id', '=', uid)], limit=1)
        if post.get('rememberMeCheckbox') and not record:
            logout_details_obj.create({
                'name': login_name,
                'save_details': True,
                'user_id': uid,
            })
        if record and not post.get('rememberMeCheckbox'):
            record.unlink()
        return request.redirect('/web/session/logout')


class WebHome(Home):
    """Extended Home controller for login-related operations."""

    def web_login(self, redirect=None, **kw):
        """Add the saved login details to the standard login page."""
        response = super().web_login(redirect=redirect, **kw)
        if not getattr(response, 'is_qweb', False):
            return response
        base_url = request.env['logout.popup'].sudo().get_base_url()
        log_data_list = []
        # Saved entries are shown to anonymous visitors on the login page by
        # design; read them as superuser so no public access rule is needed.
        for log_data in request.env['logout.popup'].sudo().search(
                [('save_details', '=', True)]):
            log_data_list.append([
                log_data.name,
                '{}/web/image?model=res.users&id={}&field=image_1920'.format(
                    base_url, log_data.user_id.id),
                log_data.user_id.name,
            ])
        response.qcontext['login_data'] = log_data_list
        return response
