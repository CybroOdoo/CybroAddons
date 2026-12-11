# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions,(odoo@cybrosys.com)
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
from markupsafe import Markup
from werkzeug.exceptions import BadRequest

from odoo import _, http, tools
from odoo.addons.website.controllers.main import Website
from odoo.http import request


class rozzWebsite(Website):
    @http.route(['/about_theme_rozz'], type='http', auth='public', website=True)
    def about_rozz_page(self, **kwargs):
        return request.render('cts_theme_rozz.rozz_about_page', {})

    @http.route(['/services_theme_rozz'], type='http', auth='public', website=True)
    def service_page(self, **kwargs):
        return request.render('cts_theme_rozz.rozz_services_page', {})

    @http.route(['/project_theme_rozz'], type='http', auth='public', website=True)
    def project_page(self, **kwargs):
        return request.render('cts_theme_rozz.rozz_project_page', {})

    @http.route(['/project_details_theme_rozz'], type='http', auth='public', website=True)
    def project_details_page(self, **kwargs):
        return request.render('cts_theme_rozz.rozz_portfolio_details_page', {})

    @http.route(['/team_theme_rozz'], type='http', auth='public', website=True)
    def team_page(self, **kwargs):
        return request.render('cts_theme_rozz.rozz_team_page', {})

    @http.route('/cts_theme_rozz/subscribe', type='http', auth='public', methods=['POST'], website=True, csrf=False)
    def subscribe_newsletter(self, **kwargs):
        """Store newsletter subscriptions in Odoo without extra module dependencies."""
        csrf_token = request.params.pop('csrf_token', None)
        if request.session.uid and not request.validate_csrf(csrf_token):
            raise BadRequest('Session expired (invalid CSRF token)')

        is_ajax = request.httprequest.headers.get('X-Requested-With') == 'XMLHttpRequest'
        email = (kwargs.get('email_from') or kwargs.get('email') or '').strip()

        if not email or not tools.single_email_re.match(email):
            error_msg = _('Please enter a valid email address.')
            if is_ajax:
                return request.make_json_response({'success': False, 'message': error_msg}, status=400)
            return request.render('cts_theme_rozz.rozz_subscribe_result', {
                'success': False,
                'message': error_msg,
            }, status=400)

        Partner = request.env['res.partner'].sudo()
        partner = Partner.search([('email', '=ilike', email)], limit=1)
        if not partner:
            partner = Partner.create({
                'name': email,
                'email': email,
            })

        company_email = request.env.company.email or email
        request.env['mail.mail'].sudo().create({
            'subject': _('New Newsletter Subscription: %s', email),
            'email_from': email,
            'email_to': company_email,
            'body_html': Markup('<p>%s</p>') % _('New newsletter subscriber: %s', email),
            'auto_delete': False,
        })

        success_msg = _('Thank you for subscribing!')
        if is_ajax:
            return request.make_json_response({'success': True, 'message': success_msg})
        return request.render('cts_theme_rozz.rozz_subscribe_result', {
            'success': True,
            'message': success_msg,
        })
