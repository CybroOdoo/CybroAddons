# -*- coding: utf-8 -*-
################################################################################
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
################################################################################
from odoo import fields, models


class CollegeLocation(models.Model):
    """This class is used to create new model college location."""
    _name = 'college.location'
    _description = 'College Locations'
    _rec_name = 'country_id'

    country_id = fields.Many2one('res.country', required=True, help='Country Name')
    description = fields.Text(required=True,
                              help='Small description of the college')
    image = fields.Image(required=True, help='Image')
    location = fields.Char(required=True, help='Location')
    phone = fields.Char(required=True,
                        help='Phone number to contact the college')
    email = fields.Char(required=True,
                        help='Email to contact the college')
    about_us = fields.Text(required=True,
                           help='About the college')
