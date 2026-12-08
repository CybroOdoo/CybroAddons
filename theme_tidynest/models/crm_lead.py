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
from datetime import datetime, time
from urllib.parse import urlencode

from odoo import api, fields, models

from .tidynest_service import FREQUENCIES


class CrmLead(models.Model):
    """Cleaning bookings requested on the website."""
    _inherit = 'crm.lead'

    tidynest_reference = fields.Char(
        string='Booking Reference', readonly=True, copy=False, index=True,
        help='Reference of the cleaning booking given to the customer.')
    tidynest_service_id = fields.Many2one(
        'tidynest.service', string='Cleaning Service', ondelete='set null',
        help='Service booked by the customer.')
    tidynest_bedrooms = fields.Integer(
        string='Bedrooms', help='Number of bedrooms to clean.')
    tidynest_bathrooms = fields.Integer(
        string='Bathrooms', help='Number of bathrooms to clean.')
    tidynest_addon_ids = fields.Many2many(
        'tidynest.service.addon', string='Extras',
        help='Extras added to the booking.')
    tidynest_frequency = fields.Selection(
        FREQUENCIES, string='Frequency',
        help='How often the cleaning repeats.')
    tidynest_booking_date = fields.Date(
        string='Cleaning Date', index=True,
        help='Date chosen by the customer for the cleaning.')
    tidynest_slot = fields.Char(
        string='Arrival Time', index=True,
        help='Arrival time chosen by the customer, as a 24-hour time.')
    tidynest_access = fields.Char(
        string='Access', help='How the team gets into the home.')
    tidynest_payment_preference = fields.Selection(
        [('card', 'Card after the clean'), ('cash', 'Cash after the clean'),
         ('transfer', 'Bank transfer after the clean')],
        string='Payment Preference',
        help='How the customer plans to pay once the cleaning is done.')
    tidynest_estimated_total = fields.Monetary(
        string='Estimated Total', currency_field='company_currency',
        help='Price of the booking computed when the customer confirmed it.')
    tidynest_status = fields.Selection(
        [('requested', 'Requested'), ('confirmed', 'Confirmed'),
         ('completed', 'Completed'), ('cancelled', 'Cancelled')],
        string='Booking Status', compute='_compute_tidynest_status',
        help='Status of the booking for the customer, from the stage of the '
             'lead and the cleaning date.')

    @api.depends('active', 'lost_reason_id', 'stage_id.is_won',
                 'tidynest_booking_date')
    def _compute_tidynest_status(self):
        """Derive the status of a booking from the lead."""
        today = fields.Date.context_today(self)
        for lead in self:
            if not lead.tidynest_reference:
                lead.tidynest_status = False
            elif not lead.active and lead.lost_reason_id:
                lead.tidynest_status = 'cancelled'
            elif lead.tidynest_booking_date and lead.tidynest_booking_date < today:
                lead.tidynest_status = 'completed'
            elif lead.stage_id.is_won:
                lead.tidynest_status = 'confirmed'
            else:
                lead.tidynest_status = 'requested'

    @api.model_create_multi
    def create(self, vals_list):
        """Give each new booking its reference."""
        for vals in vals_list:
            if vals.get('tidynest_service_id') and not vals.get('tidynest_reference'):
                vals['tidynest_reference'] = self.env['ir.sequence'] \
                    .next_by_code('tidynest.booking') or self.env._('New')
        return super().create(vals_list)

    def action_tidynest_cancel(self):
        """Cancel the booking as the customer: the lead is marked lost."""
        reason = self.env.ref('theme_tidynest.lost_reason_cancelled')
        self.sudo().action_set_lost(lost_reason_id=reason.id)

    def _tidynest_slot_taken(self, website, date, slot):
        """Tell whether a date and time reached the capacity of the team.

        :param website: the website with the capacity.
        :param date: the cleaning date.
        :param slot: the arrival time as a string.
        """
        count = self.sudo().with_context(active_test=True).search_count([
            ('tidynest_booking_date', '=', date),
            ('tidynest_slot', '=', slot),
            ('tidynest_reference', '!=', False),
        ])
        return count >= website.tidynest_slot_capacity

    def _tidynest_slot_label(self):
        """Return the arrival time of the booking as 8:00 AM."""
        self.ensure_one()
        hour = int((self.tidynest_slot or '08:00').split(':')[0])
        return '{}:00 {}'.format(hour % 12 or 12, 'AM' if hour < 12 else 'PM')

    def _tidynest_event(self):
        """Return the start, the end and the texts of the calendar event."""
        self.ensure_one()
        hour = int((self.tidynest_slot or '08:00').split(':')[0])
        day = self.tidynest_booking_date
        start = datetime.combine(day, time(hour))
        end = datetime.combine(day, time(min(hour + 3, 23)))
        return {
            'start': start,
            'end': end,
            'title': 'TidyNest - {}'.format(self.tidynest_service_id.name),
            'place': ', '.join(filter(None, [
                self.street, self.street2, self.city, self.zip])),
            'details': 'Booking reference {}'.format(self.tidynest_reference),
        }

    def _tidynest_calendar_links(self):
        """Return the links that add the booking to the calendar apps."""
        self.ensure_one()
        event = self._tidynest_event()
        stamp = '%Y%m%dT%H%M%S'
        google = 'https://calendar.google.com/calendar/render?{}'.format(
            urlencode({
                'action': 'TEMPLATE', 'text': event['title'],
                'dates': '{}/{}'.format(
                    event['start'].strftime(stamp),
                    event['end'].strftime(stamp)),
                'details': event['details'], 'location': event['place']}))
        outlook = 'https://outlook.live.com/calendar/0/deeplink/compose?{}' \
            .format(urlencode({
                'path': '/calendar/action/compose', 'rru': 'addevent',
                'subject': event['title'],
                'startdt': event['start'].strftime('%Y-%m-%dT%H:%M:%S'),
                'enddt': event['end'].strftime('%Y-%m-%dT%H:%M:%S'),
                'body': event['details'], 'location': event['place']}))
        base = '/booking/{}/ics'.format(self.tidynest_reference)
        return {'google': google, 'outlook': outlook,
                'apple': '{}?inline=1'.format(base), 'file': base}

    def _tidynest_ics(self):
        """Return the calendar file of the booking as a string."""
        self.ensure_one()
        event = self._tidynest_event()
        stamp = '%Y%m%dT%H%M%S'
        lines = [
            'BEGIN:VCALENDAR', 'VERSION:2.0',
            'PRODID:-//TidyNest//Booking//EN', 'BEGIN:VEVENT',
            'UID:{}@tidynest'.format(self.tidynest_reference),
            'DTSTAMP:{}Z'.format(
                fields.Datetime.now().strftime('%Y%m%dT%H%M%S')),
            'DTSTART:{}'.format(event['start'].strftime(stamp)),
            'DTEND:{}'.format(event['end'].strftime(stamp)),
            'SUMMARY:{}'.format(event['title']),
            'LOCATION:{}'.format(event['place']),
            'DESCRIPTION:{}'.format(event['details']),
            'END:VEVENT', 'END:VCALENDAR']
        return '\r\n'.join(lines)
