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
    """ This class is inherited to add custom fields and also
        super the validate button. """
    _inherit = 'stock.picking'

    consignment_id = fields.Many2one('sale.consignment',
                                     string="Consignment ID",
                                     help='Related Consignment Id')

    def button_validate(self):
        """ Update source location to consignment location before validating,
        then recalculate done quantities on the consignment order. """
        for picking in self:
            consignment_id = picking.sale_id.consignment_id
            if consignment_id:
                picking.location_id = consignment_id.location_dest_id
                picking.move_ids.location_id = consignment_id.location_dest_id
                picking.move_line_ids.location_id = consignment_id.location_dest_id
        res = super().button_validate()
        for picking in self:
            consignment_id = picking.sale_id.consignment_id
            if consignment_id:
                sale_order = self.env['sale.order'].search([
                    ('consignment_id', '=', consignment_id.id)])
                for record in consignment_id.consignment_line_ids:
                    quantity = sum(
                        rec.product_uom_qty for order in sale_order for rec in
                        order.order_line if rec.product_id.id == record.product_id.id)
                    record.done_quantity = quantity
        return res


