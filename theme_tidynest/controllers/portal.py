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
from odoo.http import request, route

from odoo.addons.portal.controllers.portal import CustomerPortal


class TidyNestPortal(CustomerPortal):
    """My Bookings in the portal: the cleaning bookings of the customer."""

    def _prepare_home_portal_values(self, counters):
        """Count the bookings of the customer for the portal home card."""
        values = super()._prepare_home_portal_values(counters)
        if 'tidynest_booking_count' in counters:
            values['tidynest_booking_count'] = request.env['crm.lead'] \
                .sudo().search_count(self._booking_domain())
        return values

    def _booking_domain(self):
        """Return the domain of the bookings of the current user."""
        return [('tidynest_reference', '!=', False),
                ('partner_id', '=', request.env.user.partner_id.id)]

    @route('/my/bookings', type='http', auth='user', website=True,
           sitemap=False)
    def my_bookings(self, **kwargs):
        """List the bookings of the customer, soonest first."""
        bookings = request.env['crm.lead'].sudo().with_context(
            active_test=False).search(self._booking_domain())
        bookings = bookings.sorted(
            lambda b: (b.tidynest_booking_date or b.create_date.date(),
                       b.tidynest_slot or ''))
        return request.render('theme_tidynest.my_bookings', {
            'bookings': bookings,
            'user': request.env.user,
            'pageName': 'my_bookings',
        })

    @route('/my/bookings/<string:reference>/cancel', type='http',
           auth='user', website=True, methods=['POST'], sitemap=False)
    def cancel_booking(self, reference, **kwargs):
        """Cancel a booking of the customer that has not happened yet."""
        booking = request.env['crm.lead'].sudo().search(
            self._booking_domain() + [('tidynest_reference', '=', reference)],
            limit=1)
        if booking and booking.tidynest_status in ('requested', 'confirmed'):
            booking.action_tidynest_cancel()
            booking.message_post(body=request.env._('Cancelled by the customer.'))
        return request.redirect('/my/bookings')
