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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models
from odoo.exceptions import AccessError, UserError

from .cold_chain_tools import qa_disposition
from odoo.addons.pharmaceutical_base.models.qa_disposition import qa_disposition as base_qa_disposition


class PharmaColdHoldLine(models.Model):
    """Specific lot and quantity placed on Temperature Hold during an excursion."""
    _name = 'pharma.cold.hold.line'
    _description = 'Cold Chain Quarantined Stock Line'
    _order = 'id desc'

    def _compute_display_name(self):
        for rec in self:
            parts = []
            if rec.excursion_id:
                parts.append(rec.excursion_id.name)
            if rec.lot_id:
                parts.append(rec.lot_id.name)
            rec.display_name = ' - '.join(parts) if parts else f"Hold Line #{rec.id}"

    excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        required=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        related='excursion_id.company_id',
        store=True,
        index=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        required=True,
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        required=True,
    )
    package_id = fields.Many2one(
        comodel_name='stock.package',
    )
    owner_id = fields.Many2one(
        comodel_name='res.partner',
    )
    quantity = fields.Float(
        string='Held Quantity',
        required=True,
        digits='Product Unit of Measure',
    )
    uom_id = fields.Many2one(
        comodel_name='uom.uom',
        string='Unit of Measure',
        related='product_id.uom_id',
        readonly=True,
    )
    source_location_id = fields.Many2one(
        comodel_name='stock.location',
        required=True,
    )
    hold_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Temperature Hold Location',
        required=True,
    )
    hold_picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Hold Transfer',
        readonly=True,
    )
    release_picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Disposition Transfer',
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ('held', 'On Hold'),
            ('released', 'Released to Stock'),
            ('rejected', 'Rejected & Disposed'),
        ],
        string='Status',
        default='held',
        required=True,
    )

    def _select_source_quants(self, source_location):
        """Return positive quants at source_location ordered so exact (package, owner) matches come first."""
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', '=', self.product_id.id),
            ('lot_id', '=', self.lot_id.id),
            ('location_id', '=', source_location.id),
            ('quantity', '>', 0),
        ], order='id')
        if not quants:
            return quants

        pkg_id = self.package_id.id
        owner_id = self.owner_id.id
        exact = quants.filtered(lambda q: q.package_id.id == pkg_id and q.owner_id.id == owner_id)
        same_owner_unpackaged = quants.filtered(
            lambda q: not q.package_id and q.owner_id.id == owner_id and q not in exact
        )
        rest = quants - exact - same_owner_unpackaged
        return exact + same_owner_unpackaged + rest

    def _prepare_move_line_vals_from_quants(self, move, picking, source_location, dest_location, company):
        """Build stock.move.line vals from actual quants so package_id and owner_id are preserved."""
        uom = self.product_id.uom_id
        remaining = self.quantity
        vals_list = []

        for quant in self._select_source_quants(source_location):
            if uom.compare(remaining, 0.0) <= 0:
                break
            take_qty = min(remaining, quant.quantity)
            if uom.compare(take_qty, 0.0) <= 0:
                continue
            pkg = quant.package_id
            # Keep the package at destination when the entire quant moves; unpack if partial.
            result_pkg_id = pkg.id if (pkg and uom.compare(take_qty, quant.quantity) == 0) else False
            vals_list.append({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': self.product_id.id,
                'product_uom_id': uom.id,
                'lot_id': self.lot_id.id,
                'package_id': pkg.id if pkg else False,
                'result_package_id': result_pkg_id,
                'owner_id': quant.owner_id.id if quant.owner_id else False,
                'quantity': take_qty,
                'picked': True,
                'location_id': source_location.id,
                'location_dest_id': dest_location.id,
                'company_id': company.id,
            })
            remaining -= take_qty

        if uom.compare(remaining, 0.0) > 0:
            vals_list.append({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': self.product_id.id,
                'product_uom_id': uom.id,
                'lot_id': self.lot_id.id,
                'package_id': self.package_id.id if self.package_id else False,
                'result_package_id': False,
                'owner_id': self.owner_id.id if self.owner_id else False,
                'quantity': remaining,
                'picked': True,
                'location_id': source_location.id,
                'location_dest_id': dest_location.id,
                'company_id': company.id,
            })
        return vals_list

    def _run_disposition_transfer(self, source_location, dest_location, origin):
        """Create and validate an internal QA hold/release/reject transfer for this line."""
        self.ensure_one()
        company = self.excursion_id.company_id or self.env.company
        # The internal operation type is archived while Storage Locations is
        # disabled; active types are preferred, archived ones still usable.
        picking_type = self.env['stock.picking.type'].with_context(active_test=False).search([
            ('code', '=', 'internal'),
            ('company_id', '=', company.id),
        ], order='active desc, sequence, id', limit=1)

        if not picking_type:
            raise UserError(self.env._(
                "No internal transfer operation type exists for company '%s'. "
                "Create one in Inventory before moving temperature hold stock.",
                company.name,
            ))

        picking = self.env['stock.picking'].sudo().create({
            'picking_type_id': picking_type.id,
            'location_id': source_location.id,
            'location_dest_id': dest_location.id,
            'origin': origin,
            'company_id': company.id,
            'move_ids': [(0, 0, {
                'product_id': self.product_id.id,
                'product_uom_qty': self.quantity,
                'product_uom': self.product_id.uom_id.id,
                'location_id': source_location.id,
                'location_dest_id': dest_location.id,
                'company_id': company.id,
            })],
        })
        # qa_disposition() (server-only) lets this QA move pass the cold-chain
        # and the base lot-status checks.
        with qa_disposition():
            picking.action_confirm()

            MoveLine = self.env['stock.move.line'].sudo()
            for move in picking.move_ids:
                move.move_line_ids.unlink()
                ml_vals = self._prepare_move_line_vals_from_quants(
                    move, picking, source_location, dest_location, company,
                )
                if ml_vals:
                    MoveLine.create(ml_vals)
                move.picked = True

            with base_qa_disposition():
                picking.with_context(pharma_qa_disposition=True)._action_done()
        return picking

    def _execute_hold_transfer(self):
        """Creates and validates an internal stock transfer to move ONLY the held quantity to hold location."""
        picking = self._run_disposition_transfer(
            self.source_location_id,
            self.hold_location_id,
            f"Cold Excursion {self.excursion_id.name}",
        )
        if picking:
            self.hold_picking_id = picking.id
        return picking

    def _execute_release_transfer(self):
        """Moves held stock back from Temperature Hold location to original source location."""
        picking = self._run_disposition_transfer(
            self.hold_location_id,
            self.source_location_id,
            f"Release: {self.excursion_id.name}",
        )
        if picking:
            self.release_picking_id = picking.id
            self.state = 'released'
        return picking

    def _execute_reject_transfer(self, rejected_dest):
        """Moves held stock from Temperature Hold location to the Rejected Location."""
        picking = self._run_disposition_transfer(
            self.hold_location_id,
            rejected_dest,
            f"Reject: {self.excursion_id.name}",
        )
        if picking:
            self.release_picking_id = picking.id
            self.state = 'rejected'
        return picking

    def _check_qa_line_disposition(self, error_msg):
        if not (self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa') or self.env.su):
            raise AccessError(error_msg)
        for line in self:
            if line.state != 'held':
                raise UserError(self.env._(
                    "Hold line for %(prod)s (Lot %(lot)s) is already %(state)s.",
                    prod=line.product_id.display_name,
                    lot=line.lot_id.name,
                    state=line.state,
                ))
            if not line.excursion_id.stability_note:
                raise UserError(self.env._(
                    "Please enter a QA Stability Assessment note on excursion %s before disposition.",
                    line.excursion_id.name,
                ))

    def action_qa_release(self):
        """Release individual held line(s) back to their original storage location."""
        self._check_qa_line_disposition(self.env._("Only QA personnel can release cold chain stock."))
        excursions = self.mapped('excursion_id')
        for line in self:
            line._execute_release_transfer()
            line.excursion_id.message_post(body=self.env._(
                "QA released hold line: %(prod)s (Lot %(lot)s, Qty %(qty)g) back to %(loc)s.",
                prod=line.product_id.display_name,
                lot=line.lot_id.name,
                qty=line.quantity,
                loc=line.source_location_id.complete_name,
            ))
        for exc in excursions:
            exc._sync_state_from_hold_lines()
        return True

    def action_qa_reject(self):
        """Reject individual held line(s) and move them to the company's Rejected Location."""
        self._check_qa_line_disposition(self.env._("Only QA personnel can reject cold chain stock."))
        excursions = self.mapped('excursion_id')
        for line in self:
            company = line.excursion_id.company_id or self.env.company
            rejected_dest = company.pharma_rejected_location_id
            if not rejected_dest:
                raise UserError(self.env._(
                    "No Rejected Location configured for %(company)s! Configure one under Settings > Pharmaceutical ERP.",
                    company=company.name,
                ))
            line._execute_reject_transfer(rejected_dest)
            line.excursion_id.message_post(body=self.env._(
                "QA rejected hold line: %(prod)s (Lot %(lot)s, Qty %(qty)g) moved to %(loc)s.",
                prod=line.product_id.display_name,
                lot=line.lot_id.name,
                qty=line.quantity,
                loc=rejected_dest.complete_name,
            ))
        for exc in excursions:
            exc._sync_state_from_hold_lines()
        return True

