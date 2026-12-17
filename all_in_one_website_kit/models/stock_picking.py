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


class StockPicking(models.Model):
    """Inherit stock picking and add return order fields."""
    _inherit = 'stock.picking'

    return_order_id = fields.Many2one(
        'sale.return',
        help="Shows the return order of the current transfer."
    )

    return_order_pick_id = fields.Many2one(
        'sale.return',
        help="Shows the return order picking of the current return order."
    )

    return_order_picking = fields.Boolean(
        help="Helps identify delivery and return picking. "
             "True if the transfer is a return picking, otherwise False."
    )

    def button_validate(self):
        """Update return order state after return picking is validated."""
        res = super().button_validate()

        for picking in self:
            return_order = picking.return_order_pick_id

            if not return_order:
                continue

            # Check whether all pickings belonging to the return order
            # are completed.
            if all(
                line.state == 'done'
                for line in return_order.stock_picking_ids
            ):
                return_order.write({'state': 'done'})

        return res

