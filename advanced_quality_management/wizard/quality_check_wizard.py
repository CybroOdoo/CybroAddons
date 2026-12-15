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
from odoo import models, fields
from odoo.exceptions import UserError


class QualityCheckFailureWizard(models.TransientModel):
    _name = 'quality.check.failure.wizard'
    _description = 'Quality Check Failure Options'

    picking_id = fields.Many2one('stock.picking', string='Transfer', required=True, readonly=True,
                                 help='The receipt or transfer that failed the quality check.')
    line_ids = fields.One2many('quality.check.failure.line', 'wizard_id', string='Failed Lines',
                               help='The list of individual failed products and their failure handling options.')

    def _get_or_create_damaged_location(self):
        """
        Locate or create the internal stock location to route failed products.
        Checks the custom 'Failed Products Location' setting first. If not configured,
        falls back to 'WH/Stock/Damaged'.
        """
        failed_loc_param = self.env['ir.config_parameter'].sudo().get_str(
            'advanced_quality_management.qc_failed_location_id')
        if failed_loc_param:
            failed_location = self.env['stock.location'].browse(int(failed_loc_param))
            if failed_location.exists():
                return failed_location

        damaged_location = self.env['stock.location'].search([
            ('complete_name', '=ilike', 'WH/Stock/Damaged')
        ], limit=1)
        if not damaged_location:
            parent_loc = self.env['stock.location'].search([
                ('complete_name', '=ilike', 'WH/Stock')
            ], limit=1)
            if not parent_loc:
                parent_loc = self.picking_id.location_dest_id
            damaged_location = self.env['stock.location'].create({
                'name': 'Damaged',
                'location_id': parent_loc.id,
                'usage': 'internal',
            })
        return damaged_location

    def action_store_to_stock(self):
        """
        Store failed products to stock anyway, moving failed quantities to the damaged location,
        generating internal failure costs, and validating the picking.
        """
        self.ensure_one()
        damaged_location = self._get_or_create_damaged_location()

        for line in self.line_ids:
            check = line.check_id
            check.sudo()._create_internal_failure_cost()
            qty_passed = check.qty_passed
            qty_failed = check.qty_failed
            if qty_passed == 0.0 and qty_failed == 0.0:
                qty_failed = line.total_qty
                qty_passed = 0.0

            moves = self.picking_id.move_ids.filtered(
                lambda m: m.product_id == line.product_id and m.state not in ('cancel', 'done'))
            for move in moves:
                if qty_passed > 0.0 and qty_failed > 0.0:
                    # 1. Update the original move to have the passed quantity
                    move.product_uom_qty = qty_passed
                    move.quantity = qty_passed
                    if move.move_line_ids:
                        move.move_line_ids.write({'quantity': qty_passed})

                    # 2. Create a new move for the failed quantity, going to damaged location
                    self.env['stock.move'].create({
                        'description_picking': self.env._("Failed QC: %s", move.product_id.display_name),
                        'product_id': move.product_id.id,
                        'product_uom_qty': qty_failed,
                        'quantity': qty_failed,
                        'uom_id': move.uom_id.id,
                        'picking_id': self.picking_id.id,
                        'location_id': move.location_id.id,
                        'location_dest_id': damaged_location.id,
                        'state': 'assigned',
                    })
                elif qty_failed > 0.0:
                    # All quantity failed: update destination of original move to damaged location
                    move.location_dest_id = damaged_location.id
                    if move.move_line_ids:
                        move.move_line_ids.write({'location_dest_id': damaged_location.id})

        return self.picking_id.with_context(bypass_failed_qc_check=True).button_validate()

    def action_return_products(self):
        """
        Return the specified return quantities of the failed products to the supplier,
        routing the rest of the failed products to the damaged stock location (if stored),
        cancelling or validating the original picking as appropriate.
        """
        self.ensure_one()
        picking = self.picking_id
        damaged_location = self._get_or_create_damaged_location()

        # Validate return quantities
        for line in self.line_ids:
            if line.return_qty < 0:
                raise UserError(self.env._("Return quantity cannot be negative."))
            if line.return_qty > line.total_qty:
                raise UserError(self.env._("Return quantity cannot exceed the total failed quantity of %(product)s "
                                           "(%(qty)s).",
                                           product=line.product_id.display_name,
                                           qty=line.total_qty))

        # Create the return picking if there is any return quantity
        has_returns = any(line.return_qty > 0 for line in self.line_ids)
        return_picking = None
        if has_returns:
            return_picking_type = picking.picking_type_id.return_picking_type_id or picking.picking_type_id
            return_picking = self.env['stock.picking'].create({
                'partner_id': picking.partner_id.id,
                'picking_type_id': return_picking_type.id,
                'location_id': picking.location_dest_id.id,
                'location_dest_id': picking.location_id.id,
                'origin': self.env._("Return of failed quality checks from %s", picking.name),
                'return_id': picking.id,
            })

        for line in self.line_ids:
            check = line.check_id
            qty_passed = check.qty_passed
            qty_failed = check.qty_failed
            if qty_passed == 0.0 and qty_failed == 0.0:
                # Fallback to older test cases where quantities were not explicitly filled
                qty_failed = line.total_qty
                qty_passed = 0.0

            stored_failed_qty = qty_failed - line.return_qty

            moves = picking.move_ids.filtered(
                lambda m: m.product_id == line.product_id and m.state not in ('cancel', 'done'))
            for move in moves:
                if line.return_qty > 0 and return_picking:
                    self.env['stock.move'].create({
                        'description_picking': self.env._("Return of %s", move.product_id.display_name),
                        'product_id': move.product_id.id,
                        'product_uom_qty': line.return_qty,
                        'uom_id': move.uom_id.id,
                        'picking_id': return_picking.id,
                        'location_id': return_picking.location_id.id,
                        'location_dest_id': return_picking.location_dest_id.id,
                        'origin_returned_move_id': move.id,
                    })

                # Now adjust the moves of the original picking
                if qty_passed > 0.0 and stored_failed_qty > 0.0:
                    # 1. Original move gets the passed quantity (normal destination)
                    move.product_uom_qty = qty_passed
                    move.quantity = qty_passed
                    if move.move_line_ids:
                        move.move_line_ids.write({'quantity': qty_passed})

                    # 2. Create a new move for stored failed quantity (damaged destination)
                    self.env['stock.move'].create({
                        'description_picking': self.env._("Failed QC (Stored): %s", move.product_id.display_name),
                        'product_id': move.product_id.id,
                        'product_uom_qty': stored_failed_qty,
                        'quantity': stored_failed_qty,
                        'uom_id': move.uom_id.id,
                        'picking_id': picking.id,
                        'location_id': move.location_id.id,
                        'location_dest_id': damaged_location.id,
                        'state': 'assigned',
                    })
                elif qty_passed > 0.0:
                    # Only passed quantity is received
                    move.product_uom_qty = qty_passed
                    move.quantity = qty_passed
                    if move.move_line_ids:
                        move.move_line_ids.write({'quantity': qty_passed})
                elif stored_failed_qty > 0.0:
                    # Only stored failed quantity is received (goes to damaged)
                    move.product_uom_qty = stored_failed_qty
                    move.quantity = stored_failed_qty
                    move.location_dest_id = damaged_location.id
                    if move.move_line_ids:
                        move.move_line_ids.write({
                            'quantity': stored_failed_qty,
                            'location_dest_id': damaged_location.id
                        })
                else:
                    # Nothing is received
                    move._action_cancel()

        active_moves = picking.move_ids.filtered(lambda m: m.state not in ('cancel', 'done'))
        if not active_moves:
            picking.action_cancel()
            res = True
        else:
            res = picking.with_context(bypass_failed_qc_check=True).button_validate()

        if return_picking:
            return_picking.action_confirm()
            return_picking.action_assign()

        return res


class QualityCheckFailureLine(models.TransientModel):
    _name = 'quality.check.failure.line'
    _description = 'Quality Check Failure Line'

    wizard_id = fields.Many2one('quality.check.failure.wizard', required=True, ondelete='cascade',
                                help='Link back to the parent failure wizard.')
    check_id = fields.Many2one('quality.check', string='Quality Check', required=True,
                               help='The failed quality check reference.')
    product_id = fields.Many2one('product.product', related='check_id.product_id', string='Product', readonly=True,
                                 help='The product that failed inspection.')
    total_qty = fields.Float(string='Total Quantity', readonly=True,
                             help='The total quantity of this product in the transfer.')
    return_qty = fields.Float(string='Return Quantity', required=True,
                              help='The portion of the failed quantity to return back to the vendor.')
