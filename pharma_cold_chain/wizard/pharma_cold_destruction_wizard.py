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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..models.cold_chain_tools import DESTRUCTION_METHODS, qa_disposition
from odoo.addons.pharmaceutical_base.models.qa_disposition import qa_disposition as base_qa_disposition


class PharmaColdDestructionWizard(models.TransientModel):
    """Controlled destruction wizard for rejected cold-chain excursion stock."""
    _name = 'pharma.cold.destruction.wizard'
    _description = 'Cold Chain Controlled Destruction Wizard'

    excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        required=True,
        default=lambda self: self.env.company,
    )
    destruction_date = fields.Date(
        required=True,
        default=fields.Date.today,
    )
    destruction_method = fields.Selection(
        selection=DESTRUCTION_METHODS,
    )
    witness_id = fields.Many2one(
        comodel_name='res.users',
    )
    certificate = fields.Binary(
        string='Destruction Certificate',
        attachment=True,
    )
    certificate_filename = fields.Char()
    notes = fields.Text(string='Destruction Notes')
    line_ids = fields.One2many(
        comodel_name='pharma.cold.destruction.wizard.line',
        inverse_name='wizard_id',
        string='Stock to Destroy',
    )

    def _get_destruction_location(self, product=None):
        """Return Odoo's Inventory Adjustment location (inventory loss)."""
        loc = product.property_stock_inventory if product else False
        if not loc or loc.usage != 'inventory':
            loc = self.env['stock.location'].sudo().search([
                ('usage', '=', 'inventory'),
                ('scrap_location', '=', False),
                ('company_id', 'in', (self.company_id.id, False)),
            ], limit=1)
        if not loc:
            loc = self.company_id.scrap_location_id
        if not loc:
            raise UserError(self.env._(
                "No Inventory Adjustment (Inventory Loss) location is configured."
            ))
        return loc

    def action_confirm_destruction(self):
        """Move rejected stock from Rejected Location to Inventory Adjustment and record destruction."""
        self.ensure_one()
        if not (self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa') or self.env.su):
            raise AccessError(self.env._("Only QA personnel can authorize pharmaceutical destruction."))
        if self.destruction_date and self.destruction_date > fields.Date.today():
            raise ValidationError(self.env._("Destruction date cannot be in the future."))
        if not self.destruction_method:
            raise ValidationError(self.env._("Select a Destruction Method before confirming."))
        if not self.witness_id:
            raise ValidationError(self.env._("Select a Witness before confirming."))
        if not self.certificate:
            raise ValidationError(self.env._("Attach the Destruction Certificate before confirming."))

        lines_to_destroy = self.line_ids.filtered(
            lambda entry: entry.uom_id.compare(entry.quantity, 0.0) > 0
        )
        if not lines_to_destroy:
            raise ValidationError(self.env._("Specify a positive quantity to destroy on at least one line."))

        for line in lines_to_destroy:
            if line.uom_id.compare(line.quantity, line.available_qty) > 0:
                raise ValidationError(self.env._(
                    "Cannot destroy %(qty)s of batch %(lot)s: only %(avail)s available in %(loc)s.",
                    qty=line.quantity, lot=line.lot_id.name,
                    avail=line.available_qty, loc=line.location_id.display_name,
                ))

        company = self.company_id or self.env.company
        # The internal operation type is archived while Storage Locations is disabled.
        picking_type = self.env['stock.picking.type'].sudo().with_context(active_test=False).search([
            ('code', '=', 'internal'),
            ('company_id', '=', company.id),
        ], order='active desc, sequence, id', limit=1)
        if not picking_type:
            raise UserError(self.env._("No internal operation type found for destruction transfer."))

        origin = self.env._("Destruction: %s", self.excursion_id.name)
        created = self.env['stock.picking']
        dest_names = set()

        with qa_disposition():
            for line in lines_to_destroy:
                dest_loc = self._get_destruction_location(line.product_id)
                dest_names.add(dest_loc.display_name)
                picking = self.env['stock.picking'].sudo().create({
                    'picking_type_id': picking_type.id,
                    'location_id': line.location_id.id,
                    'location_dest_id': dest_loc.id,
                    'origin': origin,
                    'company_id': company.id,
                    'move_ids': [(0, 0, {
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.quantity,
                        'product_uom': line.product_id.uom_id.id,
                        'location_id': line.location_id.id,
                        'location_dest_id': dest_loc.id,
                        'company_id': company.id,
                    })],
                })
                picking.action_confirm()
                for move in picking.move_ids:
                    move.move_line_ids.unlink()
                    self.env['stock.move.line'].sudo().create({
                        'move_id': move.id,
                        'picking_id': picking.id,
                        'product_id': line.product_id.id,
                        'product_uom_id': line.product_id.uom_id.id,
                        'lot_id': line.lot_id.id,
                        'package_id': line.package_id.id if line.package_id else False,
                        'result_package_id': False,
                        'owner_id': line.owner_id.id if line.owner_id else False,
                        'quantity': line.quantity,
                        'picked': True,
                        'location_id': line.location_id.id,
                        'location_dest_id': dest_loc.id,
                        'company_id': company.id,
                    })
                    move.picked = True
                with base_qa_disposition():
                    picking.with_context(pharma_qa_disposition=True)._action_done()
                created |= picking

        Quant = self.env['stock.quant'].sudo()
        fully_destroyed = all(
            entry.uom_id.compare(
                Quant._get_available_quantity(
                    entry.product_id, entry.location_id,
                    lot_id=entry.lot_id,
                    package_id=entry.package_id or None,
                    owner_id=entry.owner_id or None,
                    strict=True,
                ),
                0.0,
            ) <= 0
            for entry in self.line_ids
        )

        method_label = dict(DESTRUCTION_METHODS).get(self.destruction_method, self.destruction_method)
        summary_lines = ', '.join(
            f"{entry.lot_id.name} ({entry.quantity:g} {entry.uom_id.name})" for entry in lines_to_destroy
        )
        body = self.env._(
            "Controlled Destruction completed on %(date)s via %(method)s (Witness: %(witness)s). "
            "Destroyed: %(items)s → %(dest)s (%(pickings)s).",
            date=self.destruction_date,
            method=method_label,
            witness=self.witness_id.name,
            items=summary_lines,
            dest=', '.join(sorted(dest_names)),
            pickings=', '.join(created.mapped('name')),
        )

        self.excursion_id.sudo().write({
            'destroyed': fully_destroyed,
            'destruction_date': self.destruction_date,
            'destruction_method': self.destruction_method,
            'destruction_witness_id': self.witness_id.id,
            'destruction_certificate': self.certificate,
            'destruction_certificate_filename': self.certificate_filename,
            'destruction_picking_ids': [(4, p.id) for p in created],
        })
        self.excursion_id.message_post(body=body)
        return {'type': 'ir.actions.act_window_close'}


class PharmaColdDestructionWizardLine(models.TransientModel):
    """Per-lot/package/owner line inside the cold chain destruction wizard."""
    _name = 'pharma.cold.destruction.wizard.line'
    _description = 'Cold Chain Destruction Wizard Line'

    wizard_id = fields.Many2one(
        comodel_name='pharma.cold.destruction.wizard',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(comodel_name='product.product', readonly=True)
    lot_id = fields.Many2one(comodel_name='stock.lot', string='Batch / Lot', readonly=True)
    package_id = fields.Many2one(comodel_name='stock.package', readonly=True)
    owner_id = fields.Many2one(comodel_name='res.partner', readonly=True)
    location_id = fields.Many2one(comodel_name='stock.location', string='Rejected Location', readonly=True)
    available_qty = fields.Float(string='Available', digits='Product Unit of Measure', readonly=True)
    quantity = fields.Float(string='Quantity to Destroy', digits='Product Unit of Measure', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='UoM', readonly=True)

