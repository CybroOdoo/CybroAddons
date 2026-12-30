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


class ResConfigSettings(models.TransientModel):
    """Configuration settings for Cold Chain Management."""
    _inherit = 'res.config.settings'

    module_pharma_cold_chain = fields.Boolean(
        string='Enable Cold Chain Management',
        help='Enables Stage 3 Cold Chain management, temperature excursions, and hold segregation.',
    )
    pharma_temperature_hold_location_id = fields.Many2one(
        related='company_id.pharma_temperature_hold_location_id',
        readonly=False,
        string='Temperature Hold Location',
        help='Default internal location where stock affected by temperature excursions is held.',
    )

