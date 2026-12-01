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
import re
from datetime import datetime

from odoo import fields, http
from odoo.http import request


class WebsiteChef(http.Controller):
    """Handle restaurant bookings and newsletter subscriptions."""

    @http.route('/book_now', type='http', auth='public', website=True, methods=['POST'])
    def book_now(self, **post):
        """Create a validated booking using decimal hours for float_time."""
        name = (post.get('name') or '').strip()
        email = (post.get('email') or '').strip()
        phone = (post.get('phone') or '').strip()
        notes = (post.get('notes') or '').strip()
        try:
            day = datetime.strptime(post.get('date', ''), '%Y-%m-%d').date()
            time = datetime.strptime(post.get('time', ''), '%H:%M').time()
            persons = int(post.get('persons', 0))
        except (ValueError, TypeError):
            return self._booking_error()
        if (not name or not phone or len(name) > 200 or len(phone) > 50
                or len(email) > 254 or len(notes) > 2000 or persons < 1
                or day < fields.Date.today()
                or (email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email))):
            return self._booking_error()
        request.env['website.bookings'].sudo().create({
            'name': name, 'email': email, 'phone': phone, 'date': day,
            'time': time.hour + time.minute / 60, 'persons': persons, 'notes': notes,
        })
        return request.render('theme_the_chef.website_bookings_form_success')

    def _booking_error(self):
        return request.render('theme_the_chef.website_bookings_form_error', status=400)

    @http.route('/subscribe_newsletter', auth='public', type='jsonrpc', website=True)
    def subscribe_newsletter(self, email=''):
        """Subscribe a valid email once to the module's newsletter list."""
        email = email.strip().lower()
        if len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
            return {'error': 'Enter a valid email address.'}
        mailing_list = request.env.ref('theme_the_chef.mailing_list_chef')
        contacts = request.env['mailing.contact'].sudo()
        if contacts.search_count([('email', '=ilike', email), ('list_ids', 'in', mailing_list.ids)]):
            return {'error': 'Already subscribed to the newsletter.'}
        name = 'Website Visitor' if request.env.user._is_public() else request.env.user.partner_id.name
        contacts.create({'name': name, 'email': email, 'list_ids': [(4, mailing_list.id)]})
        return {'success': True}
