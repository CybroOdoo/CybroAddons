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
from datetime import datetime, timedelta
import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

_TIME_FORMATS = ('%I:%M %p', '%I:%M%p', '%H:%M', '%H:%M:%S', '%I %p')


class CoffeeTableBooking(models.Model):
    """Model to handle Coffee Shop Table Reservations."""
    _name = 'coffee.table.booking'
    _description = 'Coffee Shop Table Booking'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'booking_date desc, booking_time desc, id desc'

    name = fields.Char(
        string='Booking Reference',
        required=True,
        copy=False,
        readonly=False,
        index=True,
        default=lambda self: self.env._('New'),
    )
    customer_name = fields.Char(
        string='Customer Name',
        required=True,
        tracking=True,
    )
    email = fields.Char(
        string='Email ID',
        required=True,
        tracking=True,
    )
    phone = fields.Char(
        string='Phone Number',
        required=True,
        tracking=True,
    )
    booking_date = fields.Date(
        string='Booking Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    booking_time = fields.Char(
        string='Time Slot',
        required=True,
        default='10:00 AM',
        tracking=True,
    )
    guest_count = fields.Integer(
        string='Number of Persons',
        default=2,
        required=True,
        tracking=True,
    )
    table_count = fields.Integer(
        string='Number of Tables',
        default=1,
        required=True,
        tracking=True,
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Customer Partner',
        tracking=True,
    )
    user_id = fields.Many2one(
        'res.users',
        string='Assigned Staff',
        default=lambda self: False if self.env.user._is_public() else self.env.user,
        tracking=True,
    )
    website_id = fields.Many2one(
        'website',
        string='Website',
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
    )
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('done', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)
    notes = fields.Text(string='Special Requests / Notes')

    @staticmethod
    def _parse_booking_time(time_str):
        """Parse a user-supplied booking time string into a time object."""
        cleaned = (time_str or '').strip().upper()
        for fmt in _TIME_FORMATS:
            try:
                return datetime.strptime(cleaned, fmt).time()
            except ValueError:
                continue
        raise ValueError(f"Unsupported booking time format: {time_str!r}")

    @api.constrains('booking_time', 'guest_count', 'table_count')
    def _check_booking_details(self):
        """Ensure guest/table counts are positive and booking time is valid."""
        for record in self:
            if record.guest_count <= 0:
                raise ValidationError(_('Number of persons must be at least 1.'))
            if record.table_count <= 0:
                raise ValidationError(_('Number of tables must be at least 1.'))
            try:
                self._parse_booking_time(record.booking_time)
            except ValueError as err:
                raise ValidationError(
                    _('Please enter a valid time slot (e.g. "10:00 AM" or "14:30").')
                ) from err

    @api.model_create_multi
    def create(self, vals_list):
        """Assign booking sequence and safely associate partner for logged-in users."""
        new_label = self.env._('New')
        is_public = self.env.user._is_public()
        is_internal = self.env.user.has_group('base.group_user')
        for vals in vals_list:
            if not vals.get('name') or vals.get('name') in ('New', new_label):
                vals['name'] = (
                    self.env['ir.sequence'].sudo().next_by_code('coffee.table.booking')
                    or new_label
                )
            if not vals.get('partner_id') and not is_public:
                if is_internal:
                    email = vals.get('email')
                    if email:
                        partner = self.env['res.partner'].search(
                            [('email', '=', email)], limit=1
                        )
                        if not partner:
                            partner = self.env['res.partner'].create({
                                'name': vals.get('customer_name') or email,
                                'email': email,
                                'phone': vals.get('phone', False),
                            })
                        vals['partner_id'] = partner.id
                else:
                    vals['partner_id'] = self.env.user.partner_id.id
        return super().create(vals_list)

    def action_confirm(self):
        """Confirm the booking reservation and schedule a calendar event if available."""
        for record in self:
            record.write({'state': 'confirmed'})
            if 'calendar.event' in self.env and record.booking_date:
                try:
                    parsed_time = self._parse_booking_time(record.booking_time or '10:00 AM')
                except ValueError:
                    _logger.warning(
                        'Skipping calendar event for booking %s: invalid time %r',
                        record.name,
                        record.booking_time,
                    )
                    continue
                start_dt = datetime.combine(record.booking_date, parsed_time)
                stop_dt = start_dt + timedelta(hours=1, minutes=30)
                self.env['calendar.event'].create({
                    'name': f"Coffee Table Booking: {record.customer_name} ({record.guest_count} guests)",
                    'start': start_dt,
                    'stop': stop_dt,
                    'allday': False,
                    'description': (
                        f"Reference: {record.name}\n"
                        f"Customer: {record.customer_name}\n"
                        f"Email: {record.email}\n"
                        f"Phone: {record.phone}\n"
                        f"Tables: {record.table_count}\n"
                        f"Notes: {record.notes or ''}"
                    ),
                    'partner_ids': [(4, record.partner_id.id)] if record.partner_id else [],
                })

    def action_done(self):
        """Mark booking as completed."""
        self.write({'state': 'done'})

    def action_cancel(self):
        """Cancel the booking."""
        self.write({'state': 'cancelled'})

    def action_draft(self):
        """Reset booking back to draft."""
        self.write({'state': 'draft'})
