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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PharmaRecallBatch(models.Model):
    """Batch in scope for a product recall."""
    _name = 'pharma.recall.batch'
    _description = 'Pharma Recalled Batch'

    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        required=True,
        index=True,
        ondelete='cascade',
        help='Parent product recall operation.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        required=True,
        index=True,
        ondelete='restrict',
        domain="[('lot_status', '=', 'released'), ('is_sold', '=', True)]",
        help='Batch or lot number subject to recall.',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        related='lot_id.product_id',
        string='Product',
        store=True,
        readonly=True,
        help='Product associated with the recalled batch.',
    )
    total_produced_qty = fields.Float(
        string='Total Produced Quantity',
        digits='Product Unit of Measure',
        compute='_compute_batch_quantities',
        help='Total manufactured quantity recorded for this batch.',
    )
    total_delivered_qty = fields.Float(
        string='Total Delivered Quantity',
        digits='Product Unit of Measure',
        compute='_compute_batch_quantities',
        help='Total quantity of this batch shipped and delivered to customers.',
    )
    withdrawal_id = fields.Many2one(
        comodel_name='pharma.retention.withdrawal',
        string='Sample Withdrawal',
        readonly=True,
        copy=False,
        ondelete='set null',
        help='Reserve sample withdrawn for this batch during recall evaluation.',
    )
    retention_verdict = fields.Selection(
        selection=[('genuine', 'Genuine'), ('not_genuine', 'Not Genuine')],
        string='CoA Verdict',
        readonly=True,
        copy=False,
        help='CoA re-test verdict on the reserve sample of this batch.',
    )
    previous_lot_status = fields.Char(
        readonly=True,
        copy=False,
        help='Lot status before this recall was initiated, restored on cancel or release.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """A batch added while the recall is Under Evaluation is held too."""
        lines = super().create(vals_list)
        for recall in lines.recall_id.filtered(lambda r: r.state == 'under_evaluation'):
            recall.sudo()._pharma_hold_batches(
                self.env._("the recall is under evaluation"),
                lots=lines.filtered(lambda b: b.recall_id == recall).lot_id)
        return lines

    def unlink(self):
        """A batch taken out of the recall before it is initiated gets back
        the status it had before its investigation hold."""
        for recall in self.recall_id.filtered(
                lambda r: r.state in ('draft', 'under_evaluation')):
            recall.sudo()._pharma_restore_batch_lot_statuses(
                self.filtered(lambda b: b.recall_id == recall))
        return super().unlink()

    @api.depends('lot_id')
    def _compute_batch_quantities(self):
        """Compute total manufactured and dispatched quantities for the batch."""
        for rec in self:
            if not rec.lot_id:
                rec.total_produced_qty = 0.0
                rec.total_delivered_qty = 0.0
                continue
            # Done productions
            mo_lines = self.env['stock.move.line'].search([
                ('lot_id', '=', rec.lot_id.id),
                '|', ('production_id', '!=', False), ('move_id.production_id', '!=', False),
                ('state', '=', 'done')
            ])
            prod_uom = rec.lot_id.product_id.uom_id
            rec.total_produced_qty = sum(
                line.product_uom_id._compute_quantity(line.quantity, prod_uom) for line in mo_lines
            )

            # Done customer deliveries
            del_lines = self.env['stock.move.line'].search([
                ('lot_id', '=', rec.lot_id.id),
                ('state', '=', 'done'),
                ('location_dest_id.usage', '=', 'customer'),
                ('location_id.usage', '!=', 'customer'),
            ])
            # Done customer returns
            ret_lines = self.env['stock.move.line'].search([
                ('lot_id', '=', rec.lot_id.id),
                ('state', '=', 'done'),
                ('location_id.usage', '=', 'customer'),
                ('location_dest_id.usage', '!=', 'customer'),
            ])
            rec.total_delivered_qty = max(
                0.0,
                sum(line.product_uom_id._compute_quantity(line.quantity, prod_uom) for line in del_lines)
                - sum(line.product_uom_id._compute_quantity(line.quantity, prod_uom) for line in ret_lines),
            )

    @api.constrains('recall_id', 'lot_id')
    def _check_unique_lot(self):
        """Prevent adding the same batch / lot twice to the same recall."""
        for rec in self:
            if not rec.recall_id or not rec.lot_id:
                continue
            if self.search_count([
                ('id', '!=', rec.id),
                ('recall_id', '=', rec.recall_id.id),
                ('lot_id', '=', rec.lot_id.id),
            ]):
                raise ValidationError(self.env._(
                    "Batch / Lot %s is already included in this recall.",
                    rec.lot_id.display_name,
                ))

