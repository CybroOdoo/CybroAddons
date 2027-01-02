# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Fansa Jabeen A(odoo@cybrosys.com)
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
from odoo import api, fields, models


class SaleOrder(models.Model):
    """Model for extending the sale order to include a selection of packs."""
    _inherit = 'sale.order'

    product_pack_ids = fields.Many2many(
        'product.product',
        'sale_order_product_pack_rel',
        string='Select Pack',
        domain=[('is_pack', '=', True)],
        help='The selected pack product for the sale order.'
    )

    @api.onchange('product_pack_ids')
    def _onchange_product_pack_ids(self):
        """Perform actions when the selected pack product changes."""
        if self.product_pack_ids:
            new_order_lines = []
            for rec in self.product_pack_ids:
                product_already_added = any(
                    line.product_id.id == rec._origin.id for line in
                    self.order_line)
                if not product_already_added:
                    new_order_lines.append((0, 0, {
                        'product_id': rec.id,
                        'name': rec.name,
                        'product_uom_qty': 1,
                        'price_unit': rec.pack_price,
                    }))
                    self.order_line = new_order_lines
        elif not self.product_pack_ids:
            self.order_line = [(5, 0, 0)]

    def action_confirm(self):
        """Override the action_confirm method to create stock moves
        for pack products."""
        res = super().action_confirm()
        # 'product_uom' of stock.move was renamed in Odoo 20.0; the unit of
        # the move is the unit of the component product, as before.
        move_fields = self.env['stock.move']._fields
        uom_field = next(
            (name for name in ('product_uom_id', 'uom_id')
             if name in move_fields), None)
        for line in self.order_line:
            if line.product_id.is_pack:
                for record in line.product_id.pack_products_ids:
                    for rec in self.picking_ids:
                        move_vals = {
                            'product_id': record.product_id.id,
                            'product_uom_qty': record.quantity * line.product_uom_qty,
                            'picking_id': rec.id,
                            'location_id': rec.location_id.id,
                            'location_dest_id': rec.location_dest_id.id,
                        }
                        if uom_field:
                            move_vals[uom_field] = record.product_id.uom_id.id
                        move = rec.move_ids.create(move_vals)
                        move._action_confirm()
        return res


class SaleOrderLine(models.Model):
    """Inherit the model sale.order.line to add extra functionality and
    fields"""
    _inherit = 'sale.order.line'

    def _prepare_invoice_line(self, **optional_values):
        """Prepare the values to create the new invoice line for a sales order line.

        :param optional_values: any parameter that should be added to the returned invoice line
        :rtype: dict
        """
        self.ensure_one()
        # Rely on the standard values (the previous hard-copied dict of the
        # core method goes stale with every version) and only force the
        # unit price of pack products to 0, as before.
        res = super()._prepare_invoice_line(**optional_values)
        if self.product_id.is_pack and 'price_unit' not in optional_values:
            res['price_unit'] = 0
        return res
