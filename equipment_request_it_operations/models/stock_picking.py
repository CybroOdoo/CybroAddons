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


class StockPicking(models.Model):
    """
    Model representing internal transfers related to equipment requests.
    This model inherits from the `stock.picking` model and adds a Many2one
    field `equipment_transfer_id` to link internal transfers with equipment
    requests.
    This field is used to associate internal transfers with the corresponding
    equipment request.
    """
    _inherit = 'stock.picking'

    equipment_transfer_id = fields.Many2one(
        'equipment.request', string='Equipment',
        help="Equipment request that generated this internal transfer")
