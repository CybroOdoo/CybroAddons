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


class StockPickingBatch(models.Model):
    """
    Extends 'stock.picking.batch' with barcode-scanning state fields.

    Mirrors the barcode tracking fields from stock.picking so that batch
    transfers can record the latest scan context. Helper methods expose
    the required data to the barcode JS client actions.
    """
    _inherit = 'stock.picking.batch'

    barcode_recent_scan = fields.Char(string='Recent Scan',
                                      help="Stores the latest scanned barcode value.")
    last_scan_tracking = fields.Char(string='Recent Scan Tracking',
                                     help="Stores the tracking or serial information from the last scan.")
    last_scanned_product = fields.Many2one('product.product', string='Recent Scanned Product',
                                           help="Represents the product identified from the most recent barcode scan.")

    def batch_barcode_move_line_fields(self):
        """Return the fields required for batch barcode move lines."""
        return ["product_id", "quantity_product_uom", "location_id", "location_dest_id", "picking_id",
                "quantity_product_uom", "tracking", "move_id", "result_package_id", "lot_id", "is_barcode_scanned"]

    def get_barcode_batch_move_line(self):
        """Return barcode-related move line data for the batch."""
        self.ensure_one()
        response = self.move_line_ids.sorted(key=lambda line: line.write_date).batch_read(self.batch_barcode_move_line_fields())
        return response

    def action_barcode_validate(self):
        """Validate the batch from the barcode screen.

        Scanned quantities are flagged as picked first. If Odoo removes
        transfers with nothing processed from the batch, say so instead of
        reporting a silent success.
        """
        self.ensure_one()
        pickings = self.picking_ids.filtered(lambda picking: picking.state not in ('done', 'cancel'))
        pickings._barcode_mark_picked()
        pickings._barcode_check_something_picked()
        result = self.with_context(skip_sms=True).action_done()
        if result is not True and isinstance(result, dict):
            return result
        detached = pickings.filtered(lambda picking: picking.batch_id != self and picking.state != 'done')
        if detached:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'type': 'warning',
                    'sticky': True,
                    'title': self.env._("Transfers removed from the batch"),
                    'message': self.env._(
                        "Nothing was processed for %(pickings)s, so it was removed from %(batch)s "
                        "and left open.",
                        pickings=", ".join(detached.mapped('name')), batch=self.name),
                    'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                },
            }
        return result

    def get_barcode_batch_unavailable_moves(self):
        """Return the open moves of the batch that have no move line yet (e.g. not in stock)."""
        self.ensure_one()
        moves = self.picking_ids.move_ids.filtered(
            lambda move: move.state not in ('done', 'cancel') and not move.move_line_ids)
        return [{
            'id': move.id,
            'product_name': move.product_id.display_name,
            'picking_name': move.picking_id.name,
            'product_uom_qty': move.product_uom_qty,
        } for move in moves]

    def get_barcode_batch_fields(self):
        """Return the fields required for batch barcode operations."""
        return ["name", "picking_type_id", "state", "barcode_recent_scan", "last_scan_tracking", "last_scanned_product"]

    def get_barcode_batch(self):
        """Read and return barcode-related batch data."""
        self.ensure_one()
        response = self.read(self.get_barcode_batch_fields())
        response[0]['picking_type'] = self.picking_type_id.code
        return response

    def open_batch_record(self):
        """Open the custom batch barcode client action."""
        return {
            "type": "ir.actions.client",
            "name": self.name,
            "tag": "custom_batch_lines_client_action",
            "target": "current",
            'params': {'id': self.id,
                       'name': self.name},
        }

    def open_batch_picking(self):
        """Open the current batch picking record in form view."""
        return {
            'name': self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking.batch',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }
