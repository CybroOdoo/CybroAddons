# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    """Inherits the model and added required fields"""
    _inherit = 'purchase.order.line'

    cw_qty = fields.Float(string='CW-Qty', digits=(16, 4),
                          help="Catch weight quantity.")
    cw_uom_id = fields.Many2one('uom.uom', string='CW-Uom',
                                compute='_compute_cw_uom_id', store=True,
                                readonly=False,
                                help="Catch weight unit of measure.")
    cw_received = fields.Float(string='CW-Received', readonly=True,
                               compute='_compute_cw_invoiced_cw_received',
                               digits=(16, 4),
                               help="CW received quantity.")
    cw_invoiced = fields.Float(string='CW-Invoiced', readonly=True,
                               compute='_compute_cw_invoiced_cw_received',
                               digits=(16, 4),
                               help="CW invoiced quantity after invoice "
                                    "has created.")

    @api.onchange('product_id', 'product_qty')
    def _onchange_product_id_product_qty(self):
        """Change product and product quantity
        Calculating the cw unit of measure and cw quantity"""
        for rec in self:
            if rec.product_id.catch_weight_ok:
                rec.price_unit = rec.product_id.list_price
                rec.cw_uom_id = rec.product_id.cw_uom_id.id
                if rec.cw_uom_id == rec.uom_id:
                    rec.product_qty = rec.cw_qty
                else:
                    rec.cw_qty = rec.product_qty * rec.product_id.average_cw_qty

    @api.onchange('cw_qty')
    def _onchange_cw_qty(self):
        """Change the cw qty"""
        for rec in self:
            if rec.product_id.catch_weight_ok and rec.product_id.average_cw_qty != 0:
                if rec.cw_uom_id == rec.uom_id:
                    rec.product_qty = rec.cw_qty
                else:
                    rec.product_qty = rec.cw_qty / rec.product_id.average_cw_qty

    @api.depends('product_id')
    def _compute_cw_uom_id(self):
        """Take the catch weight unit of measure from the product"""
        for rec in self:
            rec.cw_uom_id = rec.product_id.cw_uom_id

    @api.depends('qty_received', 'qty_invoiced', 'product_id.average_cw_qty')
    def _compute_cw_invoiced_cw_received(self):
        """Calculate the catch weight received and invoiced quantities"""
        for rec in self:
            rec.cw_received = rec.qty_received * rec.product_id.average_cw_qty
            rec.cw_invoiced = rec.qty_invoiced * rec.product_id.average_cw_qty
