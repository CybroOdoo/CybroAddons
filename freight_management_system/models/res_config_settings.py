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
from odoo import fields, models


class ResCompany(models.Model):
    """Company rates for the handling charges we work out ourselves."""
    _inherit = 'res.company'

    freight_rate_per_km = fields.Monetary(
        string="Own Vehicle: Rate per km", currency_field='currency_id',
        help="Charged to the customer for every km our own vehicle drives to collect or deliver the cargo.")
    freight_rate_per_kg = fields.Monetary(
        string="Own Vehicle: Rate per kg", currency_field='currency_id',
        help="Charged to the customer for every kg our own vehicle carries when it collects or delivers.")
    freight_min_handling_charge = fields.Monetary(
        string="Own Vehicle: Minimum Charge", currency_field='currency_id',
        help="A collection or delivery with our own vehicle is never charged less than this.")
    freight_dg_surcharge = fields.Monetary(
        string="Dangerous Goods Surcharge", currency_field='currency_id',
        help="Added to every option of a shipment with dangerous cargo. Zero: no surcharge.")


class ResConfigSettings(models.TransientModel):
    """Freight settings: carrier rating limit, handling rates and the dangerous goods charge."""
    _inherit = 'res.config.settings'

    freight_min_carrier_rating = fields.Float(
        string="Minimum Carrier Rating", digits=(2, 1), config_parameter='freight_management_system.min_carrier_rating',
        default=0.0)
    freight_rate_per_km = fields.Monetary(related='company_id.freight_rate_per_km', readonly=False)
    freight_rate_per_kg = fields.Monetary(related='company_id.freight_rate_per_kg', readonly=False)
    freight_min_handling_charge = fields.Monetary(related='company_id.freight_min_handling_charge', readonly=False)
    freight_dg_surcharge = fields.Monetary(related='company_id.freight_dg_surcharge', readonly=False)
