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
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """Booking settings in the website settings."""
    _inherit = 'res.config.settings'

    tidynest_slots = fields.Char(
        related='website_id.tidynest_slots', readonly=False,
        string='Arrival Times',
        help='Arrival times offered to customers, as 24-hour times separated by commas.')
    tidynest_slot_capacity = fields.Integer(
        related='website_id.tidynest_slot_capacity', readonly=False,
        string='Bookings per Time',
        help='Number of bookings the team can take at the same date and time.')
    tidynest_closed_weekday = fields.Selection(
        related='website_id.tidynest_closed_weekday', readonly=False,
        string='Closed Day',
        help='Weekday on which the team does not visit.')
    tidynest_booking_days = fields.Integer(
        related='website_id.tidynest_booking_days', readonly=False,
        string='Booking Window (days)',
        help='Number of days ahead that customers can book.')
    tidynest_blocked_dates = fields.Char(
        related='website_id.tidynest_blocked_dates', readonly=False,
        string='Blocked Dates',
        help='Days closed for booking, as YYYY-MM-DD dates separated by commas.')
    tidynest_blocked_warning = fields.Char(
        string='Blocked Dates Warning',
        compute='_compute_tidynest_blocked_warning',
        help='Warns when bookings already exist on the blocked days.')

    @api.depends('tidynest_blocked_dates')
    def _compute_tidynest_blocked_warning(self):
        """Count the bookings that exist on the blocked days."""
        for settings in self:
            warning = False
            try:
                days = [
                    fields.Date.to_date(token.strip())
                    for token in (settings.tidynest_blocked_dates or '').split(',')
                    if token.strip()]
            except ValueError:
                days = []
            if days:
                count = self.env['crm.lead'].sudo().search_count([
                    ('tidynest_booking_date', 'in', days),
                    ('tidynest_reference', '!=', False),
                ])
                if count:
                    warning = self.env._(
                        '%s booking(s) already exist on these days. They are '
                        'kept: contact those customers.', count)
            settings.tidynest_blocked_warning = warning
