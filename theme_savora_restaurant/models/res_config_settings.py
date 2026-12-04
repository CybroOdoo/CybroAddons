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
from odoo import api, models, fields
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    """Res config settings for restaurant reservations."""
    _inherit = 'res.config.settings'

    reservation_start_time = fields.Float(
        config_parameter='restaurant.reservation_start_time',
        default=17.0,
        help="Specify the starting time for restaurant reservations."
    )
    reservation_end_time = fields.Float(
        config_parameter='restaurant.reservation_end_time',
        default=23.0,
        help="Specify the ending time for restaurant reservations."
    )
    reservation_slot_interval = fields.Integer(
        string="Slot Interval (Minutes)",
        config_parameter='restaurant.reservation_slot_interval',
        default=30,
        help="Specify the duration of each reservation slot in minutes."
    )

    @api.constrains('reservation_start_time', 'reservation_end_time', 'reservation_slot_interval')
    def _check_reservation_schedule(self):
        for settings in self:
            if not 0 <= settings.reservation_start_time < settings.reservation_end_time < 24:
                raise ValidationError(self.env._('Reservation hours must be between 0 and 24, with closing after opening.'))
            if settings.reservation_slot_interval <= 0:
                raise ValidationError(self.env._('The reservation slot interval must be positive.'))
