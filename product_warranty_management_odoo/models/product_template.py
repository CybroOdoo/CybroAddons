# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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


class ProductTemplate(models.Model):
    """
    Inherit product.template to add warranty-related fields, enabling the
    tracking of warranty availability, duration, and expiration for products.
    """
    _inherit = 'product.template'

    is_warranty_available = fields.Boolean(
        string="Warranty Available",
        help="Check this box if the product has a warranty available.")
    warranty_duration = fields.Integer(
        string="Warranty Duration (months)",
        help="The duration of the warranty in months.")
    warranty_expiry = fields.Date(
        string="Warranty Expiry Date",
        help="The date when the product warranty expires.")
