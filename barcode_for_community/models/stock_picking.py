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
from odoo.exceptions import UserError


class StockPicking(models.Model):
    """
    Extends 'stock.picking' with barcode-scanning state fields.

    Added fields track whether the transfer was initiated via barcode,
    which model was most recently scanned, the last tracking reference,
    and the last scanned product. Custom actions allow opening the barcode
    transfer view directly from the kanban card.
    """
    _inherit = 'stock.picking'

    with_barcode = fields.Boolean(copy=False,
                                  help="Indicates whether barcode scanning is enabled for this operation.")
    source_location_scanned = fields.Boolean(
        copy=False, help="The source location was scanned before any product (internal transfers).")
    barcode_recent_scan = fields.Char(string='Recent Scan',
                                      help="Stores the most recently scanned barcode value.")
    last_scan_tracking = fields.Char(string='Recent Scan Tracking',
                                     help="Stores the tracking number or code from the last scan.")
    last_scanned_product = fields.Many2one('product.product', string='Recent Scanned Product',
                                           help="References the product identified in the most recent barcode scan.")

    def open_record(self):
        """Open the custom stock picking client action for this record."""
        return {
            "type": "ir.actions.client",
            "name": self.name,
            "tag": "custom_location_client_action",
            "target": "current",
            "context": {
                'menu': 'custom_stock_picking_client_action',
            },
            'params': {'id': self.id,
                       'name': self.name},
        }

    def action_barcode_return(self):
        """Create a return of this done transfer and open it in the barcode screen."""
        self.ensure_one()
        if self.state != 'done':
            raise UserError(self.env._("Please validate the transfer before creating a return."))
        return_picking = self._create_return()
        # Odoo creates returns with an empty demand: return everything delivered
        return_picking.action_return_all()
        return return_picking.open_record()

    def _barcode_mark_picked(self):
        """Flag every barcode-scanned quantity as picked.

        Validation only processes picked quantities, and a batch drops a waiting
        transfer that has none, so lines scanned before this was set at scan time
        (or edited afterwards) must be flagged before validating.
        """
        self.move_ids.move_line_ids.filtered(
            lambda line: line.is_barcode_scanned and line.quantity and not line.picked).picked = True

    def _barcode_check_something_picked(self):
        """Refuse to validate from the barcode screen when nothing was scanned.

        With no picked quantity, Odoo's button_validate processes the full
        reserved demand, which on a scanning screen showing 0/N silently ships
        or receives everything.
        """
        if not self.move_ids.move_line_ids.filtered(lambda line: line.picked and line.quantity):
            raise UserError(self.env._(
                "Nothing has been scanned on %(pickings)s. Scan the products before validating.",
                pickings=", ".join(self.mapped('name'))))

    def action_barcode_validate(self):
        """Validate from the barcode screen, keeping the operation type's backorder setting."""
        self._barcode_mark_picked()
        self._barcode_check_something_picked()
        return self.with_context(skip_sms=True).button_validate()

    def open_picking(self):
        """Open the current stock picking record in form view."""
        return {
            'name': self.name,
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }

    def picking_barcode_fields(self):
        """Return the fields required for barcode picking operations."""
        return ["name", "location_id", "location_dest_id", "state", "barcode_recent_scan", "last_scan_tracking",
                "last_scanned_product", "with_barcode", "picking_type_id"]

    def get_barcode_picking(self):
        """Read and return barcode-related picking data."""
        self.ensure_one()
        response = self.read(self.picking_barcode_fields())
        for res in response:
            res['picking_type'] = self.picking_type_id.code
        return response
