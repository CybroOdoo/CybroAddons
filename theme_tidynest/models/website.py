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

from odoo import api, fields, models
from odoo.exceptions import ValidationError

DEFAULT_SLOTS = '08:00,10:00,12:00,14:00,16:00'


class Website(models.Model):
    """Booking settings of the website."""
    _inherit = 'website'

    tidynest_slots = fields.Char(
        string='Arrival Times', default=DEFAULT_SLOTS,
        help='Arrival times offered on the booking form, as 24-hour times '
             'separated by commas, for example 08:00,10:00,12:00.')
    tidynest_slot_capacity = fields.Integer(
        string='Visits per Time', default=3,
        help='Number of visits the team can take at the same date and time. '
             'A time that reaches it is shown as booked.')
    tidynest_closed_weekday = fields.Selection(
        [('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'),
         ('3', 'Thursday'), ('4', 'Friday'), ('5', 'Saturday'),
         ('6', 'Sunday'), ('none', 'Open every day')],
        string='Closed On', default='6',
        help='Day of the week without visits.')
    tidynest_blocked_dates = fields.Char(
        string='Blocked Dates',
        help='Days without visits, as dates written YYYY-MM-DD and separated '
             'by commas, for example 2026-12-25,2026-12-26. Bookings already '
             'made on these days are kept.')
    tidynest_booking_days = fields.Integer(
        string='Booking Window (days)', default=14,
        help='Number of days ahead that customers can book.')

    @api.constrains('tidynest_blocked_dates')
    def _check_tidynest_blocked_dates(self):
        """Check that each blocked date is a valid YYYY-MM-DD date."""
        for website in self:
            for token in website._tidynest_blocked_tokens():
                try:
                    fields.Date.to_date(token)
                except ValueError:
                    token = None
                if not token or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', token):
                    raise ValidationError(self.env._(
                        'Blocked dates must be written YYYY-MM-DD and '
                        'separated by commas.'))

    def _tidynest_slot_list(self):
        """Return the arrival times of the website as a list of strings."""
        self.ensure_one()
        slots = (self.tidynest_slots or DEFAULT_SLOTS).split(',')
        return [slot.strip() for slot in slots if slot.strip()]

    def _tidynest_blocked_tokens(self):
        """Return the blocked dates of the website as a list of texts."""
        self.ensure_one()
        return [token.strip() for token in
                (self.tidynest_blocked_dates or '').split(',')
                if token.strip()]

    def _tidynest_blocked_days(self):
        """Return the blocked dates of the website as a list of dates."""
        self.ensure_one()
        return [fields.Date.to_date(token)
                for token in self._tidynest_blocked_tokens()]

    def _tidynest_is_closed(self, day):
        """Tell whether the team does not visit on this date."""
        self.ensure_one()
        return (str(day.weekday()) == self.tidynest_closed_weekday
                or day in self._tidynest_blocked_days())
