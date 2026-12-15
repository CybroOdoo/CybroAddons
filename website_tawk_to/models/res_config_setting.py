# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL-3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL-3) for more details.
#
#############################################################################
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """This model is to add a property_id and widget_id in the settings"""
    _inherit = "res.config.settings"

    property_id = fields.Char(string="Property ID",
                              config_parameter='website_tawk_to.property_id',
                              help="Please enter the property id of tawk to.")
    widget_id = fields.Char(string="Widget ID",
                            config_parameter='website_tawk_to.widget_id',
                            help="Please enter the website id of tawk to.")
