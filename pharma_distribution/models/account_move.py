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
"""Account move and invoice line extensions for pharmaceutical lot tracking."""
from odoo import api, fields, models


class AccountMove(models.Model):
    """Inherit account.move to include lot manufacturing and expiry dates on invoices."""

    _inherit = 'account.move'

    def _get_invoiced_lot_values(self):
        """Enhances invoiced lot values dictionary with manufacturing and expiry dates."""
        res = super()._get_invoiced_lot_values()
        Lot = self.env['stock.lot']
        for item in res:
            lot_id = item.get('lot_id')
            if lot_id:
                lot = Lot.browse(lot_id)
                item['manufacture_date'] = lot.manufacture_date
                exp = lot.expiration_date
                item['expiry_date'] = exp.date() if exp and hasattr(exp, 'date') else (exp or False)
                item['batch_number'] = lot.name
            else:
                item['manufacture_date'] = False
                item['expiry_date'] = False
                item['batch_number'] = item.get('lot_name') or False
        return res


class AccountMoveLine(models.Model):
    """Inherit account.move.line to compute and store batch/lot details."""

    _inherit = 'account.move.line'

    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot Number',
        compute='_compute_pharma_lot_details',
        store=True,
        readonly=False,
        help='Allocated batch/lot number for this invoice line item.'
    )
    lot_ids = fields.Many2many(
        comodel_name='stock.lot',
        relation='account_move_line_stock_lot_rel',
        column1='move_line_id',
        column2='lot_id',
        string='Batches',
        compute='_compute_pharma_lot_details',
        store=True,
        readonly=False,
        help='All product batches delivered or associated with this invoice line.'
    )
    batch_number = fields.Char(
        compute='_compute_pharma_lot_details',
        store=True,
        readonly=False,
        help='Batch / Lot number displayed on invoice.'
    )
    manufacturing_date = fields.Date(
        compute='_compute_pharma_lot_details',
        store=True,
        readonly=False,
        help='Manufacturing date of the invoiced medicine batch.'
    )
    expiry_date = fields.Date(
        compute='_compute_pharma_lot_details',
        store=True,
        readonly=False,
        help='Expiry date of the invoiced medicine batch.'
    )

    @api.depends('sale_line_ids', 'sale_line_ids.move_ids', 'sale_line_ids.move_ids.move_line_ids',
                 'sale_line_ids.move_ids.move_line_ids.lot_id', 'lot_id', 'product_id')
    def _compute_pharma_lot_details(self):
        for line in self:
            if line.display_type != 'product':
                line.batch_number = False
                line.manufacturing_date = False
                line.expiry_date = False
                continue

            # 1. Retrieve delivered/allocated lots via sale_line_ids first
            lots = self.env['stock.lot']
            if line.sale_line_ids:
                move_lines = line.sale_line_ids.move_ids.move_line_ids.filtered(
                    lambda ml: ml.lot_id and ml.state == 'done'
                )
                if not move_lines:
                    move_lines = line.sale_line_ids.move_ids.move_line_ids.filtered(
                        lambda ml: ml.lot_id
                    )
                lots = move_lines.mapped('lot_id')

            if lots:
                line.lot_ids = lots
                line.batch_number = ", ".join(lots.mapped('name'))
                first_lot = lots[0]
                if not line.lot_id or line.lot_id not in lots:
                    line.lot_id = first_lot
                display_lot = line.lot_id
                line.manufacturing_date = display_lot.manufacture_date
                exp = display_lot.expiration_date
                line.expiry_date = exp.date() if exp and hasattr(exp, 'date') else (exp or False)
            elif line.lot_id:
                line.batch_number = line.lot_id.name
                line.manufacturing_date = line.lot_id.manufacture_date
                exp = line.lot_id.expiration_date
                line.expiry_date = exp.date() if exp and hasattr(exp, 'date') else (exp or False)
                line.lot_ids = line.lot_id
            else:
                line.lot_ids = False
                line.batch_number = line.batch_number or False
                line.manufacturing_date = line.manufacturing_date or False
                line.expiry_date = line.expiry_date or False
