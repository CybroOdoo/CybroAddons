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
from odoo.tools import float_compare


class PharmaRecallCustomer(models.Model):
    """Customer recipient line in a product recall for notification and reconciliation."""
    _name = 'pharma.recall.customer'
    _description = 'Pharma Recalled Customer Record'
    _inherit = ['mail.thread']

    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        required=True,
        index=True,
        ondelete='cascade',
        help='Parent product recall record.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer / Facility',
        required=True,
        index=True,
        ondelete='restrict',
        help='Customer, hospital, or pharmacy receiving the recalled goods.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        index=True,
        ondelete='restrict',
        help='Specific batch delivered to this customer.',
    )
    delivered_qty = fields.Float(
        string='Net In Market Qty',
        digits='Product Unit of Measure',
        required=True,
        readonly=True,
        default=0.0,
        tracking=True,
        help='Net remaining quantity of the batch currently in market with this customer.',
    )
    gross_delivered_qty = fields.Float(
        string='Gross Shipped Qty',
        digits='Product Unit of Measure',
        readonly=True,
        default=0.0,
        help='Total historical quantity of this batch shipped and delivered to this customer.',
    )
    previously_recovered_qty = fields.Float(
        string='Previously Recovered',
        digits='Product Unit of Measure',
        readonly=True,
        default=0.0,
        help=(
            'Quantity of this batch already recovered or justified in prior '
            'completed recalls or returns.'
        ),
    )
    notified_date = fields.Datetime(
        string='Notified On',
        readonly=True,
        tracking=True,
        help='Timestamp when the recall communication was dispatched to this customer.',
    )
    acknowledgement_status = fields.Selection(
        selection=[
            ('pending', 'Pending Response'),
            ('acknowledged', 'Acknowledged'),
            ('disputed', 'Disputed / No Stock'),
            ('already_reconciled', 'Already Recovered in Prior Recall'),
        ],
        string='Customer Acknowledgement',
        default='pending',
        required=True,
        index=True,
        tracking=True,
        help='Customer response status to the recall notification.',
    )
    acknowledgement_date = fields.Datetime(
        string='Acknowledged On',
        readonly=True,
        help='Timestamp when the customer confirmed receipt of the recall notice.',
    )
    recovered_qty = fields.Float(
        string='Recovered Quantity',
        digits='Product Unit of Measure',
        default=0.0,
        tracking=True,
        help='Quantity of stock successfully retrieved or returned by this customer.',
    )
    returned_qty = fields.Float(
        string='Returned Quantity',
        digits='Product Unit of Measure',
        readonly=True,
        default=0.0,
        copy=False,
        tracking=True,
        help='Part of the Recovered Quantity received through return transfers '
             '(already in our warehouse).',
    )
    unaccounted_qty = fields.Float(
        string='Unaccounted Quantity',
        digits='Product Unit of Measure',
        compute='_compute_unaccounted_qty',
        store=True,
        tracking=True,
        help='Remaining delivered quantity not physically recovered (delivered minus recovered).',
    )
    unaccounted_explanation = fields.Text(
        string='Unaccounted Justification',
        tracking=True,
        help=(
            'Mandatory written explanation for any quantity not physically retrieved '
            '(e.g. dispensed to patients, destroyed at pharmacy).'
        ),
    )
    recovery_picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Recovery Transfer',
        readonly=True,
        copy=False,
        ondelete='set null',
        help='Incoming transfer moving recovered stock to the Recalled Products location.',
    )

    @api.depends('delivered_qty', 'recovered_qty')
    def _compute_unaccounted_qty(self):
        """Compute the discrepancy between delivered and recovered stock."""
        for rec in self:
            rec.unaccounted_qty = max(0.0, (rec.delivered_qty or 0.0) - (rec.recovered_qty or 0.0))

    def _pharma_untouched(self):
        """Not notified and nothing recovered yet: the line still follows the
        delivery history of its batch."""
        self.ensure_one()
        return not (self.notified_date or self.recovered_qty or self.returned_qty
                    or self.recovery_picking_id)

    def _check_unaccounted_explanation_for_acknowledgement(self):
        """Block acknowledgement when recover_stock is enabled, unaccounted_qty > 0, and explanation is empty."""
        for rec in self:
            if (
                rec.recall_id.recover_stock
                and float_compare(rec.unaccounted_qty or 0.0, 0.0, precision_digits=2) > 0
                and not (rec.unaccounted_explanation and rec.unaccounted_explanation.strip())
            ):
                raise ValidationError(self.env._(
                    "Provide an Unaccounted Explanation for %(partner)s before acknowledging while Unaccounted Qty (%(qty).2f) is greater than zero.",
                    partner=rec.partner_id.display_name,
                    qty=rec.unaccounted_qty,
                ))

    def action_mark_acknowledged(self):
        """Mark customer response as acknowledged."""
        self._check_unaccounted_explanation_for_acknowledgement()
        for rec in self:
            rec.acknowledgement_status = 'acknowledged'
            rec.acknowledgement_date = fields.Datetime.now()

    @api.constrains('acknowledgement_status', 'unaccounted_explanation', 'recovered_qty', 'delivered_qty')
    def _check_acknowledgement_unaccounted_explanation(self):
        """Prevent setting acknowledgement_status to acknowledged without an explanation for unaccounted stock."""
        self.filtered(lambda r: r.acknowledgement_status == 'acknowledged')._check_unaccounted_explanation_for_acknowledgement()

    @api.constrains('recovered_qty', 'returned_qty', 'delivered_qty', 'gross_delivered_qty',
                    'previously_recovered_qty')
    def _check_quantities(self):
        """Ensure quantities are non-negative and recovered_qty does not exceed delivered_qty."""
        for rec in self:
            if (
                (rec.recovered_qty or 0.0) < 0
                or (rec.delivered_qty or 0.0) < 0
                or (rec.gross_delivered_qty or 0.0) < 0
                or (rec.previously_recovered_qty or 0.0) < 0
            ):
                raise ValidationError(self.env._("Recall customer quantities cannot be negative."))
            if float_compare(rec.returned_qty, rec.recovered_qty, precision_digits=2) > 0:
                raise ValidationError(self.env._(
                    "%(partner)s already returned %(qty)s: the recovered quantity cannot be "
                    "lower.", partner=rec.partner_id.display_name, qty=rec.returned_qty))
            if float_compare(
                rec.recovered_qty or 0.0,
                rec.delivered_qty or 0.0,
                precision_digits=2,
            ) > 0:
                raise ValidationError(self.env._(
                    "Recovered quantity (%(recovered).2f) cannot exceed Net In Market quantity (%(delivered).2f) for %(partner)s.",
                    recovered=rec.recovered_qty,
                    delivered=rec.delivered_qty,
                    partner=rec.partner_id.display_name,
                ))

    @api.constrains('recall_id', 'partner_id', 'lot_id')
    def _check_unique_customer_lot(self):
        """Prevent duplicate customer + lot lines within the same recall."""
        for rec in self:
            if not rec.recall_id or not rec.partner_id:
                continue
            domain = [
                ('id', '!=', rec.id),
                ('recall_id', '=', rec.recall_id.id),
                ('partner_id', '=', rec.partner_id.id),
                ('lot_id', '=', rec.lot_id.id if rec.lot_id else False),
            ]
            if self.search_count(domain):
                raise ValidationError(self.env._(
                    "Customer %(partner)s with Batch / Lot %(lot)s is already listed in this recall.",
                    partner=rec.partner_id.display_name,
                    lot=rec.lot_id.display_name if rec.lot_id else 'N/A',
                ))

