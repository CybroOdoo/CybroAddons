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
import re
from datetime import timedelta
from urllib.parse import quote

from odoo import fields, http
from odoo.http import request

PHONE_RE = re.compile(r'^[+()\-\s\d]{7,}$')
FREQUENCIES = ('once', 'weekly', 'fortnightly', 'monthly')
ACCESS_CHOICES = (
    "I'll be home",
    'Key with a neighbor or concierge',
    'Lockbox / door code',
    'Other (add a note)',
)
PAYMENT_CHOICES = ('card', 'cash', 'transfer')


class TidyNestBooking(http.Controller):
    """Serve the cleaning booking flow and the dynamic parts of the theme.

    A booking is a lead of the CRM: the website only collects the request, the
    team confirms it and the payment is made after the cleaning.
    """

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _catalogue(self, website):
        """Return the services, extras and rules of the booking form."""
        services = request.env['tidynest.service'].sudo() \
            ._tidynest_for_website(website)
        addons = request.env['tidynest.service.addon'].sudo().search([
            '|', ('website_id', '=', False), ('website_id', '=', website.id)])
        currency = website.company_id.currency_id
        return {
            'services': [{
                'id': service.code,
                'name': service.name,
                'desc': service.description or '',
                'base': service.price_base,
                'bed': service.price_bedroom,
                'bath': service.price_bathroom,
                'freq': service.allow_frequency,
                'beds': service.use_bedrooms,
                'time': service.duration_label or '',
                'img': '/web/image/tidynest.service/{}/image/512x512'.format(
                    service.id) if service.image else '',
            } for service in services],
            'addons': [{
                'id': addon.id,
                'name': addon.name,
                'price': addon.price,
                'icon': addon.icon or 'ph-sparkle-light',
            } for addon in addons],
            'frequencies': [
                {'id': 'once', 'label': 'One-time'},
                {'id': 'weekly', 'label': 'Weekly'},
                {'id': 'fortnightly', 'label': 'Fortnightly'},
                {'id': 'monthly', 'label': 'Monthly'},
            ],
            'days': website.tidynest_booking_days,
            'closed': website.tidynest_closed_weekday,
            'blocked': [str(day) for day in website._tidynest_blocked_days()],
            'slots': website._tidynest_slot_list(),
            'access': list(ACCESS_CHOICES),
            'currency': {
                'symbol': currency.symbol,
                'position': currency.position,
                'decimals': currency.decimal_places,
            },
        }

    def _owned_booking(self, reference):
        """Return the booking of the current user with this reference."""
        partner = request.env.user.partner_id
        return request.env['crm.lead'].sudo().with_context(
            active_test=False).search([
                ('tidynest_reference', '=', reference),
                ('partner_id', '=', partner.id),
            ], limit=1)

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    @http.route('/booking', type='http', auth='public', website=True,
                sitemap=False)
    def booking(self, service=None, **kwargs):
        """Show the booking wizard, after sign in."""
        if request.env.user._is_public():
            target = '/booking'
            if request.httprequest.query_string:
                target = '{}?{}'.format(
                    target, request.httprequest.query_string.decode())
            return request.redirect(
                '/web/login?redirect={}'.format(quote(target)))
        website = request.env.website
        user = request.env.user
        values = {
            'catalogue': self._catalogue(website),
            'selected': service or '',
            'customer': {
                'name': user.name,
                'phone': user.partner_id.phone or '',
            },
            'pageName': 'booking',
        }
        return request.render('theme_tidynest.booking_page', values)

    @http.route('/booking/confirmed/<string:reference>', type='http',
                auth='user', website=True, sitemap=False)
    def confirmed(self, reference, **kwargs):
        """Show the confirmation of a booking to its owner."""
        booking = self._owned_booking(reference)
        if not booking:
            response = request.render('theme_tidynest.booking_not_found',
                                      {'pageName': 'booking'})
            response.status_code = 404
            return response
        return request.render('theme_tidynest.booking_confirmed', {
            'booking': booking,
            'pageName': 'booking',
        })

    @http.route('/booking/<string:reference>/ics', type='http', auth='user',
                website=True, sitemap=False)
    def calendar_file(self, reference, **kwargs):
        """Download the calendar file of a booking."""
        booking = self._owned_booking(reference)
        if not booking or not booking.tidynest_booking_date:
            return request.not_found()
        # Apple Calendar on iOS and macOS opens the file when it is inline.
        disposition = 'inline' if kwargs.get('inline') else 'attachment'
        return request.make_response(booking._tidynest_ics(), headers=[
            ('Content-Type', 'text/calendar; charset=utf-8'),
            ('Content-Disposition',
             '{}; filename="tidynest-{}.ics"'.format(disposition, reference)),
        ])

    # ------------------------------------------------------------------
    # Calls of the wizard
    # ------------------------------------------------------------------

    @http.route('/booking/slots', type='jsonrpc', auth='user', website=True)
    def slots(self, date):
        """Return the arrival times of a date and whether each is booked."""
        website = request.env.website
        day = fields.Date.to_date(date)
        lead = request.env['crm.lead']
        closed = website._tidynest_is_closed(day)
        return [{
            'time': slot,
            'taken': closed or lead._tidynest_slot_taken(website, day, slot),
        } for slot in website._tidynest_slot_list()]

    @http.route('/booking/submit', type='jsonrpc', auth='user', website=True)
    def submit(self, booking):
        """Create the lead of a booking and return its reference.

        The price is computed again from the records: the amounts that the
        browser shows are never trusted.
        """
        website = request.env.website
        errors = self._validate(booking, website)
        if errors:
            return {'errors': errors}
        user = request.env.user
        Service = request.env['tidynest.service'].sudo()
        service = Service._tidynest_for_website(website).filtered(
            lambda s: s.code == booking['service'])
        addons = request.env['tidynest.service.addon'].sudo().browse(
            [int(i) for i in booking.get('addons', [])]).exists()
        bedrooms = int(booking['bedrooms']) if service.use_bedrooms else 0
        bathrooms = int(booking['bathrooms'])
        frequency = booking['frequency'] if service.allow_frequency else 'once'
        quote_values = service._tidynest_quote(bedrooms, bathrooms, addons)
        contact = booking['contact']
        address = booking['address']
        partner = user.partner_id
        partner.sudo().write({
            'phone': contact['phone'],
            'street': address['street'],
            'street2': address.get('apt') or False,
            'city': address['city'],
            'zip': address['postcode'],
        })
        lead = request.env['crm.lead'].sudo().create({
            'name': '{} - {}'.format(service.name, contact['name']),
            'type': 'opportunity',
            'partner_id': partner.id,
            'contact_name': contact['name'],
            'phone': contact['phone'],
            'email_from': partner.email,
            'street': address['street'],
            'street2': address.get('apt') or False,
            'city': address['city'],
            'zip': address['postcode'],
            'description': address.get('notes') or False,
            'tidynest_service_id': service.id,
            'tidynest_bedrooms': bedrooms,
            'tidynest_bathrooms': bathrooms,
            'tidynest_addon_ids': [(6, 0, addons.ids)],
            'tidynest_frequency': frequency,
            'tidynest_booking_date': booking['date'],
            'tidynest_slot': booking['time'],
            'tidynest_access': address.get('access'),
            'tidynest_payment_preference': booking['payment'],
            'tidynest_estimated_total': quote_values['total'],
        })
        return {'reference': lead.tidynest_reference,
                'url': '/booking/confirmed/{}'.format(lead.tidynest_reference)}

    def _validate(self, booking, website):
        """Return the problems of a submitted booking, as a list of texts."""
        errors = []
        service = request.env['tidynest.service'].sudo() \
            ._tidynest_for_website(website).filtered(
                lambda s: s.code == booking.get('service'))
        if not service:
            return ['Please choose a service.']
        try:
            day = fields.Date.to_date(booking.get('date'))
        except (TypeError, ValueError):
            day = None
        today = fields.Date.context_today(request.env.user)
        if not day or day <= today or day > today + timedelta(
                days=website.tidynest_booking_days):
            errors.append('Please choose a date within the booking window.')
        elif website._tidynest_is_closed(day):
            errors.append('We do not visit on that day.')
        elif booking.get('time') not in website._tidynest_slot_list():
            errors.append('Please choose an arrival time.')
        elif request.env['crm.lead']._tidynest_slot_taken(
                website, day, booking['time']):
            errors.append('That time has just been booked, please pick another.')
        if booking.get('frequency') not in FREQUENCIES:
            errors.append('Please choose how often.')
        if booking.get('payment') not in PAYMENT_CHOICES:
            errors.append('Please choose how you will pay.')
        contact = booking.get('contact') or {}
        address = booking.get('address') or {}
        if len((contact.get('name') or '').strip()) < 2:
            errors.append('Please enter your name.')
        if not PHONE_RE.match((contact.get('phone') or '').strip()):
            errors.append('Please enter a valid phone number.')
        if len((address.get('street') or '').strip()) < 3:
            errors.append('Please enter your street address.')
        if len((address.get('city') or '').strip()) < 2:
            errors.append('Please enter your city.')
        if len((address.get('postcode') or '').strip()) < 3:
            errors.append('Please enter your ZIP code.')
        if not booking.get('terms'):
            errors.append('Please accept the booking terms.')
        for key in ('bedrooms', 'bathrooms'):
            try:
                if not 0 <= int(booking.get(key, 0)) <= 6:
                    raise ValueError
            except (TypeError, ValueError):
                errors.append('Please check the number of rooms.')
                break
        return errors

    # ------------------------------------------------------------------
    # Reviews
    # ------------------------------------------------------------------

    @http.route('/tidynest/reviews', type='jsonrpc', auth='public',
                website=True)
    def reviews(self):
        """Return the quotes of the website testimonials, as markup."""
        website = request.env.website
        testimonials = request.env['tidynest.testimonial'].sudo().search([
            '|', ('website_id', '=', False), ('website_id', '=', website.id)])
        if not testimonials:
            return ''
        return request.env['ir.qweb']._render(
            'theme_tidynest.reviews_items', {'testimonials': testimonials})
