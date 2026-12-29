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
import re

from odoo import http
from odoo.http import request


class CineverseBookingController(http.Controller):
    """Create a CRM lead from the CineVerse booking request widget."""

    @http.route(
        '/cineverse/booking/submit',
        type='http',
        auth='public',
        website=True,
        methods=['POST'],
        csrf=True,
    )
    def submit_booking_request(self, **post):
        """Validate public booking details and create a CRM lead."""
        name = (post.get('name') or '').strip()[:120]
        email = (post.get('email') or '').strip()[:254]
        phone = (post.get('phone') or '').strip()[:40]
        film = (post.get('film') or '').strip()[:160]
        screen = (post.get('screen') or '').strip()[:100]
        showtime = (post.get('showtime') or '').strip()[:40]
        seats = post.get('seats') or ''
        total = post.get('total') or '0'

        if not name:
            return request.make_json_response(
                {'success': False, 'error': 'Please enter your full name.'}, status=400
            )
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
            return request.make_json_response(
                {'success': False, 'error': 'Please enter a valid email address.'}, status=400
            )
        seat_list = [seat.strip() for seat in seats.split(',') if seat.strip()]
        valid_seats = (
            1 <= len(seat_list) <= 8
            and len(seat_list) == len(set(seat_list))
            and all(re.fullmatch(r'[A-J](?:[1-9]|1[0-2])', seat) for seat in seat_list)
        )
        if not film or not valid_seats:
            return request.make_json_response(
                {'success': False, 'error': 'Please select valid seats before submitting.'}, status=400
            )
        try:
            estimated_total = float(total)
        except (TypeError, ValueError):
            estimated_total = 0.0
        if not 0 <= estimated_total <= 10000:
            return request.make_json_response(
                {'success': False, 'error': 'The estimated total is invalid.'}, status=400
            )

        description = (
            'Website booking request (not a confirmed reservation or payment).\n\n'
            f'Movie: {film}\n'
            f'Screen: {screen}\n'
            f'Showtime: {showtime}\n'
            f'Seats requested: {seats}\n'
            f'Estimated amount: £{estimated_total:.2f}\n'
        )
        lead = request.env['crm.lead'].sudo().with_context(
            mail_create_nosubscribe=True,
        ).create({
            'name': f'Cinema booking enquiry - {film}',
            'type': 'lead',
            'contact_name': name,
            'email_from': email,
            'phone': phone,
            'description': description,
        })
        return request.make_json_response({
            'success': True,
            'reference': f'CV-{lead.id:06d}',
        })
