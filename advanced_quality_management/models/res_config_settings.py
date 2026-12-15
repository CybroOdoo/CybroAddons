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
from odoo import models, fields


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    quality_fail_limit = fields.Integer(
        config_parameter='advanced_quality_management.quality_fail_limit',
        default=0,
        help='Maximum number of failed quality checks allowed for a vendor before displaying a warning.'
    )

    minimum_return_charge = fields.Float(
        config_parameter='advanced_quality_management.minimum_return_charge',
        default=0.0,
        help='Charge calculated as material loss when products are returned to the vendor.',
        groups='advanced_quality_management.group_quality_manager,base.group_system'
    )

    qc_failed_location_id = fields.Many2one(
        'stock.location',
        string='Failed Products Location',
        config_parameter='advanced_quality_management.qc_failed_location_id',
        domain="[('usage', '=', 'internal')]",
        help='Storage location to save products which failed the quality test.',
        groups='advanced_quality_management.group_quality_manager,base.group_system'
    )
