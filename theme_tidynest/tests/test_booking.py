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
from datetime import timedelta

from odoo import fields, http
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from .common import apply_theme


@tagged('post_install', '-at_install')
class TestTidyNestBooking(HttpCase):
    """Booking flow: wizard page, slots, submit, confirmation and portal."""

    @classmethod
    def setUpClass(cls):
        """Create the shared records."""
        super().setUpClass()
        cls.service = cls.env.ref('theme_tidynest.service_regular')
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Booking Customer',
            'login': 'tn_customer',
            'password': 'tn_customer',
            'email': 'tn_customer@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })
        website = apply_theme(cls.env)
        website.write({'tidynest_closed_weekday': '6',
                       'tidynest_blocked_dates': False})
        closed = 6
        day = fields.Date.today() + timedelta(days=2)
        while day.weekday() == closed:
            day += timedelta(days=1)
        cls.day = day

    def _booking(self, **override):
        """Return the values of a valid booking, with some overridden."""
        values = {
            'service': self.service.code, 'bedrooms': 2, 'bathrooms': 1,
            'addons': [], 'frequency': 'once', 'date': str(self.day),
            'time': '08:00', 'payment': 'cash', 'terms': True,
            'contact': {'name': 'Booking Customer', 'phone': '+1 555 0100'},
            'address': {'street': '1 Main Street', 'apt': '', 'city': 'Town',
                        'postcode': '12345', 'access': 'I will be home',
                        'notes': ''},
        }
        values.update(override)
        return values

    def test_booking_page_requires_login(self):
        """Test that booking page requires login."""
        response = self.url_open('/booking', allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertIn('/web/login', response.headers['Location'])

    def test_booking_page_renders_for_user(self):
        """Test that booking page renders for user."""
        self.authenticate('tn_customer', 'tn_customer')
        response = self.url_open('/booking')
        self.assertEqual(response.status_code, 200)
        self.assertIn('data-tn-booking', response.text)

    def test_submit_creates_lead_with_server_price(self):
        """Test that submit creates lead with server price."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking(price=1)})
        self.assertNotIn('errors', result)
        lead = self.env['crm.lead'].search(
            [('tidynest_reference', '=', result['reference'])])
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.partner_id, self.user.partner_id)
        expected = self.service._tidynest_quote(
            2, 1, self.env['tidynest.service.addon'])['total']
        self.assertAlmostEqual(lead.tidynest_estimated_total, expected)
        self.assertEqual(lead.tidynest_status, 'requested')

    def test_submit_validates(self):
        """Test that submit validates."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking(terms=False, payment='')})
        self.assertTrue(result.get('errors'))

    def test_slot_capacity(self):
        """Test that slot capacity."""
        self.authenticate('tn_customer', 'tn_customer')
        website = self.env['website'].search([], limit=1)
        website.tidynest_slot_capacity = 1
        first = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        self.assertNotIn('errors', first)
        again = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        self.assertTrue(again.get('errors'))
        slots = self.make_jsonrpc_request('/booking/slots', {
            'date': str(self.day)})
        taken = {s['time']: s['taken'] for s in slots}
        self.assertTrue(taken['08:00'])

    def test_confirmation_ics_and_portal(self):
        """Test that confirmation ics and portal."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        reference = result['reference']
        self.assertEqual(self.url_open(result['url']).status_code, 200)
        ics = self.url_open('/booking/%s/ics' % reference)
        self.assertIn('text/calendar', ics.headers['Content-Type'])
        listing = self.url_open('/my/bookings')
        self.assertIn(reference, listing.text)

    def test_portal_only_lists_own_bookings(self):
        """Test that portal only lists own bookings."""
        self.authenticate('tn_customer', 'tn_customer')
        other = self.env['crm.lead'].create({
            'name': 'Someone else', 'type': 'opportunity',
            'tidynest_service_id': self.service.id,
            'tidynest_booking_date': self.day, 'tidynest_slot': '10:00'})
        listing = self.url_open('/my/bookings')
        self.assertNotIn(other.tidynest_reference, listing.text)
        self.assertEqual(
            self.url_open('/booking/confirmed/%s' % other.tidynest_reference)
            .status_code, 404)

    def test_cancel_sets_lead_lost(self):
        """Test that cancel sets lead lost."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        lead = self.env['crm.lead'].search(
            [('tidynest_reference', '=', result['reference'])])
        response = self.url_open(
            '/my/bookings/%s/cancel' % lead.tidynest_reference,
            data={'csrf_token': http.Request.csrf_token(self)})
        self.assertEqual(response.status_code, 200)
        lead.invalidate_recordset()
        self.assertEqual(lead.tidynest_status, 'cancelled')

    def test_closed_day_is_refused(self):
        """Test that closed day is refused."""
        self.authenticate('tn_customer', 'tn_customer')
        website = self.env['website'].search([], limit=1)
        day = fields.Date.today() + timedelta(days=3)
        website.tidynest_closed_weekday = str(day.weekday())
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking(date=str(day))})
        self.assertTrue(result.get('errors'))
        slots = self.make_jsonrpc_request('/booking/slots', {'date': str(day)})
        self.assertTrue(all(slot['taken'] for slot in slots))

    def test_blocked_date_is_refused(self):
        """Test that blocked date is refused."""
        self.authenticate('tn_customer', 'tn_customer')
        website = self.env['website'].search([], limit=1)
        website.tidynest_closed_weekday = 'none'
        website.tidynest_blocked_dates = str(self.day)
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        self.assertTrue(result.get('errors'))
        slots = self.make_jsonrpc_request('/booking/slots', {
            'date': str(self.day)})
        self.assertTrue(all(slot['taken'] for slot in slots))
        with self.assertRaises(ValidationError):
            website.tidynest_blocked_dates = '25/12/2026'

    def test_calendar_options(self):
        """Test that calendar options."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking()})
        page = self.url_open(result['url']).text
        self.assertIn('calendar.google.com/calendar/render', page)
        self.assertIn('outlook.live.com/calendar', page)
        reference = result['reference']
        self.assertIn('?inline=1', page)
        inline = self.url_open('/booking/%s/ics?inline=1' % reference)
        self.assertTrue(inline.headers['Content-Disposition'].startswith('inline'))
        self.assertIn('BEGIN:VEVENT', inline.text)
        attachment = self.url_open('/booking/%s/ics' % reference)
        self.assertTrue(
            attachment.headers['Content-Disposition'].startswith('attachment'))

    def _submit_errors(self, **override):
        """Submit a booking and return its list of errors."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request('/booking/submit', {
            'booking': self._booking(**override)})
        return result.get('errors', [])

    def test_submit_refuses_unknown_service(self):
        """Test that submit refuses an unknown service."""
        self.assertEqual(self._submit_errors(service='nothing'),
                         ['Please choose a service.'])

    def test_submit_refuses_bad_dates_and_times(self):
        """Test that submit refuses invalid, past and unknown times."""
        self.assertIn('Please choose a date within the booking window.',
                      self._submit_errors(date='not a date'))
        self.assertIn('Please choose a date within the booking window.',
                      self._submit_errors(date=str(fields.Date.today())))
        self.assertIn('Please choose an arrival time.',
                      self._submit_errors(time='03:33'))

    def test_submit_refuses_taken_slot(self):
        """Test that submit refuses a time that reached the capacity."""
        website = self.env['website'].search([], limit=1)
        website.tidynest_slot_capacity = 1
        self.env['crm.lead'].create({
            'name': 'Taken', 'tidynest_service_id': self.service.id,
            'tidynest_booking_date': self.day, 'tidynest_slot': '08:00'})
        self.assertIn('That time has just been booked, please pick another.',
                      self._submit_errors())

    def test_submit_checks_every_field(self):
        """Test that submit reports each invalid field."""
        errors = self._submit_errors(
            frequency='x', payment='x', terms=False, bedrooms=99,
            contact={'name': '', 'phone': 'abc'},
            address={'street': '', 'city': '', 'postcode': ''})
        for message in ('Please choose how often.',
                        'Please choose how you will pay.',
                        'Please enter your name.',
                        'Please enter a valid phone number.',
                        'Please enter your street address.',
                        'Please enter your city.',
                        'Please enter your ZIP code.',
                        'Please accept the booking terms.',
                        'Please check the number of rooms.'):
            self.assertIn(message, errors)
        self.assertIn('Please check the number of rooms.',
                      self._submit_errors(bathrooms='many'))

    def test_booking_redirect_keeps_the_query(self):
        """Test that the login redirect keeps the query string."""
        response = self.url_open('/booking?service=regular',
                                 allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertIn('service%3Dregular', response.headers['Location'])

    def test_unknown_booking_files(self):
        """Test that an unknown booking has no calendar file or page."""
        self.authenticate('tn_customer', 'tn_customer')
        self.assertEqual(
            self.url_open('/booking/TN-NONE/ics').status_code, 404)
        self.assertEqual(
            self.url_open('/booking/confirmed/TN-NONE').status_code, 404)

    def test_portal_counter_and_unknown_cancel(self):
        """Test the portal counter and cancelling an unknown booking."""
        self.authenticate('tn_customer', 'tn_customer')
        result = self.make_jsonrpc_request(
            '/my/counters', {'counters': {'tidynest_booking_count': 'bookings'}})
        self.assertEqual(result['tidynest_booking_count'], 0)
        other = self.make_jsonrpc_request(
            '/my/counters', {'counters': {'unknown_counter': 'nothing'}})
        self.assertNotIn('unknown_counter', other)
        response = self.url_open('/my/bookings/TN-NONE/cancel', data={
            'csrf_token': http.Request.csrf_token(self)})
        self.assertEqual(response.status_code, 200)

    def test_cancel_refuses_finished_booking(self):
        """Test that a booking that already happened cannot be cancelled."""
        self.authenticate('tn_customer', 'tn_customer')
        lead = self.env['crm.lead'].create({
            'name': 'Done', 'partner_id': self.user.partner_id.id,
            'tidynest_service_id': self.service.id,
            'tidynest_booking_date': fields.Date.today() - timedelta(days=2)})
        self.url_open(
            '/my/bookings/{}/cancel'.format(lead.tidynest_reference),
            data={'csrf_token': http.Request.csrf_token(self)})
        lead.invalidate_recordset()
        self.assertEqual(lead.tidynest_status, 'completed')
        self.assertTrue(lead.active)

    def test_booking_status_flow(self):
        """Test the status of a booking: requested, confirmed, completed."""
        Lead = self.env['crm.lead']
        plain = Lead.create({'name': 'Plain lead'})
        self.assertFalse(plain.tidynest_status)
        lead = Lead.create({
            'name': 'Status', 'tidynest_service_id': self.service.id,
            'tidynest_booking_date': self.day})
        self.assertEqual(lead.tidynest_status, 'requested')
        lead.stage_id = self.env['crm.stage'].search(
            [('is_won', '=', True)], limit=1)
        self.assertEqual(lead.tidynest_status, 'confirmed')
        lead.tidynest_booking_date = fields.Date.today() - timedelta(days=1)
        self.assertEqual(lead.tidynest_status, 'completed')

    def test_quote_lines(self):
        """Test the price lines of extra rooms and extras."""
        addons = self.env['tidynest.service.addon'].search([], limit=2)
        quote = self.service._tidynest_quote(1, 3, addons)
        labels = [line[0] for line in quote['lines']]
        self.assertIn('2 extra bathrooms', labels)
        self.assertTrue(set(addons.mapped('name')) <= set(labels))
        quote = self.service._tidynest_quote(
            2, 2, self.env['tidynest.service.addon'])
        labels = [line[0] for line in quote['lines']]
        self.assertIn('1 extra bedroom', labels)
        self.assertIn('1 extra bathroom', labels)

    def test_blocked_dates_warning(self):
        """Test the warning of bookings on the blocked days."""
        Settings = self.env['res.config.settings']
        self.env['crm.lead'].create({
            'name': 'Blocked', 'tidynest_service_id': self.service.id,
            'tidynest_booking_date': self.day})
        warned = Settings.create({'tidynest_blocked_dates': str(self.day)})
        self.assertTrue(warned.tidynest_blocked_warning)
        free = Settings.create({'tidynest_blocked_dates': '2000-01-01'})
        self.assertFalse(free.tidynest_blocked_warning)
        blank = Settings.create({'tidynest_blocked_dates': False})
        self.assertFalse(blank.tidynest_blocked_warning)
        settings = Settings.new({})
        settings.tidynest_blocked_dates = 'oops'
        settings._compute_tidynest_blocked_warning()
        self.assertFalse(settings.tidynest_blocked_warning)
