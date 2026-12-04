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


class TidynestTestimonial(models.Model):
    """A customer review shown on the website."""
    _name = 'tidynest.testimonial'
    _description = 'Customer Testimonial'
    _inherit = ['image.mixin']
    _order = 'sequence, id'

    name = fields.Char(string='Customer', required=True,
                       help='Name of the customer, for example Sarah M.')
    service_id = fields.Many2one(
        'tidynest.service', string='Reviewed Service', ondelete='set null',
        help='Service the customer reviews.')
    quote = fields.Text(string='Review', required=True, translate=True,
                        help='What the customer says about the service.')
    rating = fields.Selection(
        [('1', '1'), ('2', '2'), ('3', '3'), ('4', '4'), ('5', '5')],
        string='Star Rating', default='5', required=True,
        help='Number of stars given by the customer.')
    sequence = fields.Integer(
        string='Display Order', default=10,
        help='Order of the review on the website.')
    active = fields.Boolean(
        string='Shown on Website', default=True,
        help='Inactive reviews are hidden from the website.')
    website_id = fields.Many2one(
        'website', string='Limit to Website', ondelete='cascade',
        help='Show the review on this website only. Leave empty to show it '
             'on every website.')
