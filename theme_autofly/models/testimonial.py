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


class Testimonial(models.Model):
    """model to manage testimonials"""
    _name = 'autofly.testimonial'
    _description = 'Testimonials'
    _rec_name = 'partner_id'

    partner_id = fields.Many2one('res.partner', string='Customer',
                                 required=True)
    rating = fields.Selection(selection=[('1', '1'), ('2', '2'), ('3', '3'),
                                         ('4', '4'), ('5', '5')])
    partner_name = fields.Char(
        related='partner_id.name', string="Customer Name",
        help="Name of the customer, readable on the website.")
    review = fields.Text(help='Add your review here', string="Review")
