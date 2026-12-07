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


class Product(models.Model):
    """Class to add fields like quantity, views, top-selling and
    most-viewed to product.template model"""
    _inherit = 'product.template'

    qty_sold = fields.Integer(string='Quantity sold',
                              help="Quantity Sold")
    views = fields.Integer(help="Total Views")
    top_selling = fields.Boolean(help="Whether this is a top-selling product")
    most_viewed = fields.Boolean(help="Whether this is a most-viewed product")

