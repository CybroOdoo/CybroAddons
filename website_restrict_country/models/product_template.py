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


class ProductTemplate(models.Model):
    """
        This class inherited to add some extra fields in the
        product contains the details of countries
    """
    _inherit = "product.template"

    country_availability = fields.Selection([
        ('all', 'All'),
        ('selected', 'Selected')], string="Available in countries",
        default='all', help='Can select the type all or selected')
    country_selection_ids = fields.One2many('country.details',
                                            'product_tmpl_id',
                                            string='Selected Country',
                                            help='List of countries contains '
                                                 'corresponding products')
