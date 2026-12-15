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


class WorksheetTag(models.Model):
    """Model for work sheet tags"""
    _name = "worksheet.tag"
    _description = "Tags of Vehicles Tasks"

    name = fields.Char(required=True, help='Name of the tag')
    color = fields.Integer(string='Color Index', help='Color of the tag')

    _user_uniq = models.Constraint(
        'unique (name)', "Tag name already exists !")
