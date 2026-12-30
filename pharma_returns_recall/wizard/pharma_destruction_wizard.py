# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
from ..models.complaint_stock import DESTRUCTION_METHODS, company_warehouse, picking_type, transfer_lot


class PharmaDestructionWizard(models.TransientModel):
    """Controlled destruction wizard for rejected returns and recalls."""
    _name = 'pharma.destruction.wizard'
    _description = 'Pharmaceutical Destruction Wizard'

    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Return Transfer',
        readonly=True,
    )
    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        string='Product Recall',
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
        comodel_name='pharma.destruction.wizard.line',
        inverse_name='wizard_id',
        string='Lots to Destroy',
    )

    def _get_destruction_location(self, product=None):
        """Return Odoo's Inventory Adjustment location (inventory loss)."""
        loc = product.property_stock_inventory if product else False
        if not loc:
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
        """Move disposed lots to the Inventory Loss location and record destruction."""
        self.ensure_one()
        if not (self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa') or self.env.su):
            raise AccessError(self.env._("Only QA can authorize pharmaceutical destruction."))
        if self.destruction_date and self.destruction_date > fields.Date.today():
            raise ValidationError(self.env._("Destruction date cannot be in the future."))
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

        warehouse = company_warehouse(self.env, self.company_id, self.picking_id)
        disposal = warehouse.sudo()._get_or_create_dispose_location()
        int_type = picking_type(self.env, warehouse, 'internal')
        source_ref = self.picking_id.name if self.picking_id else self.recall_id.name
        origin = self.env._("Destruction: %s", source_ref)

        created = self.env['stock.picking']
        dest_names = set()
        for line in lines_to_destroy:
            dest_loc = self._get_destruction_location(line.product_id)
            dest_names.add(dest_loc.display_name)
            created |= transfer_lot(
                self.env, line.lot_id, line.quantity, line.location_id,
                dest_loc, int_type, origin,
            )

        Quant = self.env['stock.quant'].sudo()
        fully_destroyed = all(
            entry.uom_id.compare(
                sum(
                    max(0.0, q.quantity - q.reserved_quantity)
                    for q in Quant.search([
                        ('product_id', '=', entry.product_id.id),
                        ('lot_id', '=', entry.lot_id.id),
                        ('location_id', '=', disposal.id),
                        ('quantity', '>', 0),
                    ])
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

        if self.picking_id:
            self.picking_id.write({
                'pharma_destroyed': fully_destroyed,
                'pharma_destruction_date': self.destruction_date,
                'pharma_destruction_method': self.destruction_method,
                'pharma_destruction_witness_id': self.witness_id.id,
                'pharma_destruction_certificate': self.certificate,
                'pharma_destruction_certificate_filename': self.certificate_filename,
                'pharma_destruction_picking_ids': [(4, p.id) for p in created],
            })
            self.picking_id.message_post(body=body)
        if self.recall_id:
            self.recall_id.write({
                'destroyed': fully_destroyed,
                'destruction_date': self.destruction_date,
                'destruction_method': self.destruction_method,
                'destruction_witness_id': self.witness_id.id,
                'destruction_certificate': self.certificate,
                'destruction_certificate_filename': self.certificate_filename,
                'internal_recovery_picking_ids': [(4, p.id) for p in created],
            })
            self.recall_id.message_post(body=body)
        return {'type': 'ir.actions.act_window_close'}


class PharmaDestructionWizardLine(models.TransientModel):
    """Line of lots and quantities to destroy in PharmaDestructionWizard."""
    _name = 'pharma.destruction.wizard.line'
    _description = 'Pharmaceutical Destruction Wizard Line'

    wizard_id = fields.Many2one(
        comodel_name='pharma.destruction.wizard',
        required=True,
        ondelete='cascade',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        required=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        required=True,
        readonly=True,
    )
    uom_id = fields.Many2one(
        comodel_name='uom.uom',
        related='product_id.uom_id',
        string='Unit',
        readonly=True,
    )
    location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Source Disposal Location',
        required=True,
        readonly=True,
    )
    available_qty = fields.Float(
        string='Available in Disposal',
        digits='Product Unit',
        readonly=True,
    )
    quantity = fields.Float(
        string='Quantity to Destroy',
        digits='Product Unit',
        required=True,
    )
