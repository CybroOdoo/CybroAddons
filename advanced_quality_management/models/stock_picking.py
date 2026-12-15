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


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    qc_count = fields.Integer(compute='_compute_qc_count', string='Quality Checks Count',
                              help='Number of quality checks generated for this transfer.')
    check_ids = fields.One2many('quality.check', 'picking_id', string='Quality Checks',
                                help='All quality checks associated with this transfer.')

    def _compute_qc_count(self):
        """Compute the number of quality checks of the transfer."""

        for picking in self:
            picking.qc_count = self.env['quality.check'].sudo().search_count([('picking_id', '=', picking.id)])

    def action_confirm(self):
        """Create the quality checks of the transfer when it is confirmed."""

        res = super().action_confirm()
        self._create_quality_checks()
        return res

    def action_assign(self):
        """Create the quality checks of the transfer when it is reserved."""

        res = super().action_assign()
        self._create_quality_checks()
        return res

    def button_validate(self):
        """
        Block the validation while quality checks are not completed. When a check
        has failed, open the failure wizard to return or store the failed products.
        """

        for picking in self:
            pending_checks = self.env['quality.check'].sudo().search([
                ('picking_id', '=', picking.id),
                ('state', '!=', 'completed')
            ])
            if pending_checks:
                raise UserError(self.env._("You cannot validate this transfer because there are pending quality "
                                           "checks: %s. Please complete them first.",
                                           ", ".join(pending_checks.mapped('name'))))

            if not self.env.context.get('bypass_failed_qc_check'):
                failed_checks = self.env['quality.check'].sudo().search([
                    ('picking_id', '=', picking.id),
                    ('result', '=', 'fail')
                ])
                if failed_checks:
                    wizard = self.env['quality.check.failure.wizard'].sudo().create({
                        'picking_id': picking.id,
                    })
                    for check in failed_checks:
                        total_qty = check.qty_failed
                        if not total_qty:
                            moves = picking.move_ids.filtered(lambda m: m.product_id == check.product_id)
                            total_qty = sum(moves.mapped('product_uom_qty'))
                        self.env['quality.check.failure.line'].sudo().create({
                            'wizard_id': wizard.id,
                            'check_id': check.id,
                            'total_qty': total_qty,
                            'return_qty': total_qty,
                        })
                    return {
                        'name': self.env._('Quality Check Failure Options'),
                        'type': 'ir.actions.act_window',
                        'res_model': 'quality.check.failure.wizard',
                        'view_mode': 'form',
                        'res_id': wizard.id,
                        'target': 'new',
                    }

        res = super().button_validate()
        for picking in self:
            if picking.state == 'done':
                picking._process_coq_costs()
        return res

    def _process_coq_costs(self):
        """
        Processes and creates internal failure costs (for vendor returns)
        or external failure costs (for customer returns) when a transfer is validated.
        """
        self.ensure_one()
        # 1. Purchase Return (Return to Vendor)
        if self.picking_type_id.code == 'outgoing' and self.location_dest_id.usage == 'supplier':
            min_return_charge = float(
                self.env['ir.config_parameter'].sudo().get_str(
                    'advanced_quality_management.minimum_return_charge', 0.0))
            for move in self.move_ids:
                existing = self.env['quality.cost.internal.failure'].sudo().search([
                    ('picking_id', '=', self.id),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)
                if not existing:
                    self.env['quality.cost.internal.failure'].sudo().create({
                        'failure_type': 'return_to_vendor',
                        'product_id': move.product_id.id,
                        'failed_qty': move.product_uom_qty,
                        'material_loss': move.product_uom_qty * min_return_charge,
                        'rework_cost': 0.0,
                        'delay_cost': 0.0,
                        'vendor_id': self.partner_id.id,
                        'date': fields.Date.today(),
                        'picking_id': self.id,
                    })

        # 2. Customer Return (External Failure)
        elif self.picking_type_id.code == 'incoming' and self.location_id.usage == 'customer':
            for move in self.move_ids:
                existing = self.env['quality.cost.external.failure'].sudo().search([
                    ('picking_id', '=', self.id),
                    ('product_id', '=', move.product_id.id)
                ], limit=1)
                if not existing:
                    self.env['quality.cost.external.failure'].sudo().create({
                        'complaint_ref': self.env._("Customer Return: %s", self.name),
                        'product_id': move.product_id.id,
                        'refund_amount': move.product_uom_qty * move.product_id.standard_price,
                        'replacement_cost': 0.0,
                        'support_cost': 0.0,
                        'vendor_id': move.product_id.seller_ids[
                            0].partner_id.id if move.product_id.seller_ids else False,
                        'date': fields.Date.today(),
                        'picking_id': self.id,
                    })

    def action_view_qc(self):
        """Open the quality checks of the transfer."""

        self.ensure_one()
        return {
            'name': self.env._('Quality Checks'),
            'type': 'ir.actions.act_window',
            'res_model': 'quality.check',
            'view_mode': 'list,form',
            'domain': [('picking_id', '=', self.id)],
            'context': {'default_picking_id': self.id},
        }

    def _create_quality_checks(self):
        """Create the quality checks required by the quality points of the operation type."""

        for picking in self:
            for move in picking.move_ids:
                existing = self.env['quality.check'].sudo().search_count([
                    ('picking_id', '=', picking.id),
                    ('product_id', '=', move.product_id.id)
                ])
                if existing > 0:
                    continue
                points = self.env['quality.point'].sudo().search([
                    ('picking_type_id', '=', picking.picking_type_id.id),
                    ('active', '=', True)
                ]).filtered(
                    # a point with no product category applies to every product
                    lambda p: not p.product_categ_ids or move.product_id.categ_id.id in p.product_categ_ids.ids)

                if points:
                    for point in points:
                        self.env['quality.check'].sudo().create({
                            'point_id': point.id,
                            'product_id': move.product_id.id,
                            'picking_id': picking.id,
                            'team_id': point.team_id.id,
                            'user_id': point.user_id.id,
                            'state': 'draft'
                        })
