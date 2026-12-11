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
from datetime import date, datetime
import logging

from odoo import _, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)


class CoffeeTableBookingController(http.Controller):
    """HTTP and JSON-RPC endpoints for website table reservations."""

    def _prepare_booking_vals(self, post):
        """Validate and normalize form parameters for creating a table booking."""
        customer_name = (post.get('name') or '').strip()
        email = (post.get('email') or '').strip()
        phone = (post.get('phone') or '').strip()
        if not customer_name or not email or not phone:
            raise ValidationError(_('Please provide your Name, Email, and Phone Number.'))
        if '@' not in email or '.' not in email.split('@', 1)[-1]:
            raise ValidationError(_('Please provide a valid Email address.'))

        raw_date = (post.get('date') or '').strip()
        if raw_date:
            try:
                booking_date = datetime.strptime(raw_date, '%Y-%m-%d').date()
            except ValueError as err:
                raise ValidationError(_('Please select a valid booking date.')) from err
        else:
            booking_date = date.today()

        booking_time = (post.get('time') or '10:00 AM').strip()
        try:
            guest_count = int(post.get('persons') or post.get('guest_count') or 2)
            table_count = int(post.get('tables') or post.get('table_count') or 1)
        except (ValueError, TypeError) as err:
            raise ValidationError(_('Guest and table counts must be valid numbers.')) from err

        website = getattr(request, 'website', None) or request.env.website
        return {
            'customer_name': customer_name,
            'email': email,
            'phone': phone,
            'booking_date': booking_date,
            'booking_time': booking_time,
            'guest_count': guest_count,
            'table_count': table_count,
            'notes': (post.get('notes') or '').strip(),
            'website_id': website.id if website else False,
        }

    def _create_booking(self, vals):
        """Create a table booking record without escalating anonymous partner lookup."""
        return request.env['coffee.table.booking'].with_context(
            mail_create_nosubscribe=True,
            mail_create_nolog=True,
        ).create(vals)

    @http.route(['/coffee/book_table/submit'], type='jsonrpc', auth='public', website=True)
    def submit_table_booking_json(self, **post):
        """Handle Table Booking JSON-RPC Submission."""
        try:
            vals = self._prepare_booking_vals(post)
            booking = self._create_booking(vals)
            return {
                'success': True,
                'booking_id': booking.id,
                'booking_ref': booking.name,
                'message': _(
                    'Thank you, %s! Your table reservation (%s) has been successfully placed.'
                ) % (vals['customer_name'], booking.name),
            }
        except (ValidationError, UserError) as err:
            return {'error': err.args[0]}
        except Exception:
            _logger.exception('Unexpected error while creating table booking via JSON-RPC')
            return {
                'error': _('Unable to process your reservation at the moment. Please try again.')
            }

    @http.route(
        ['/coffee/book_table'],
        type='http',
        auth='public',
        methods=['POST'],
        website=True,
        csrf=True,
    )
    def submit_table_booking_http(self, **post):
        """Handle Table Booking Form POST Fallback."""
        try:
            vals = self._prepare_booking_vals(post)
            booking = self._create_booking(vals)
            return request.redirect('/book-a-table?submitted=1&ref=%s' % booking.name)
        except (ValidationError, UserError):
            return request.redirect('/book-a-table?error=1')
        except Exception:
            _logger.exception('Unexpected error while creating table booking via HTTP POST')
            return request.redirect('/book-a-table?error=1')

    @http.route(['/book-a-table', '/reservation'], type='http', auth='public', website=True)
    def book_a_table_page(self, **kwargs):
        """Render dedicated Book a Table page."""
        return request.render('theme_coffee_shop.coffee_table_booking_page', {
            'submitted': bool(kwargs.get('submitted')),
            'error': bool(kwargs.get('error')),
            'ref': kwargs.get('ref'),
        })
