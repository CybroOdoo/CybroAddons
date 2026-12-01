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


class WebsiteBookings(models.Model):
    """Store table reservations submitted through the website."""
    _name = 'website.bookings'
    _description = 'Website Bookings'

    booking = fields.Char(
        string='Booking ID',
        copy=False,
        readonly=True,
        default=lambda self: 'New',
        help="Reference number for the reservation",
    )
    name = fields.Char(help="Name of the guest making the reservation")
    email = fields.Char(help="Email address of the guest making the reservation")
    phone = fields.Char(help="Phone number for the reservation")
    date = fields.Date(help="Reservation date")
    time = fields.Float(help="Reservation time")
    persons = fields.Integer(
        string='Guests',
        help="Number of guests for the reservation",
    )
    notes = fields.Text(help="Additional information about the reservation")

    @api.model_create_multi
    def create(self, vals_list):
        """Assign a reference number to each new reservation."""
        for vals in vals_list:
            if vals.get('booking', 'New') == 'New':
                vals['booking'] = self.env['ir.sequence'].next_by_code(
                    'website.bookings') or 'New'
        return super().create(vals_list)
