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
from odoo import fields, models


class StockLocation(models.Model):
    """Flags stock locations designated for Temperature Hold segregation."""
    _inherit = 'stock.location'

    pharma_is_temperature_hold = fields.Boolean(
        string='Temperature Hold Location',
        default=False,
        help='When set, this location is used to segregate stock quarantined during a temperature excursion.',
    )
    pharma_monitoring_point_ids = fields.One2many(
        comodel_name='pharma.cold.monitoring.point',
        inverse_name='location_id',
        string='Monitoring Points',
        help='Cold chain monitoring points watching this location.',
    )

