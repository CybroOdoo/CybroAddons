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
from odoo import api, fields, models


class SaleConsignmentLine(models.Model):
    """ This class is used to manage the sale consignment line """
    _name = "sale.consignment.line"
    _description = "Sale Consignment Line"

    @api.model
    def _default_product_domain(self):
        """This function is used to get the settings domain"""
        product_domain = self.env[
            'ir.config_parameter'].get_bool(
            'sale_consignment.consignment_product_only')
        return product_domain

    product_id = fields.Many2one('product.product', string='Products',
                                 help="Product in the consignment order line",
                                 required=True)
    demand_quantity = fields.Integer(required=True,
                                     help="Demanded quantity of the product")
    done_quantity = fields.Integer(
        help="Done quantity of the product")
    remaining_quantity = fields.Integer(
        compute='_compute_remaining_quantity',
        help="Quantity of remaining product")
    price = fields.Float(help="Price of the product")
    consignment_id = fields.Many2one('sale.consignment',
                                     string='Consignment ID',
                                     help="Consignment order this line belongs "
                                          "to")
    product_domain = fields.Boolean(default=lambda self: self._default_product_domain())

    @api.depends('demand_quantity', 'done_quantity')
    def _compute_remaining_quantity(self):
        """ This function is used to compute the remaining quantity of the
        consignment order. """
        for rec in self:
            rec.remaining_quantity = rec.demand_quantity - rec.done_quantity
