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
from .qa_disposition import qa_disposition


class StockLot(models.Model):
    """Extends stock.lot with pharma lot status, expiry, and QA traceability."""
    _inherit = 'stock.lot'

    lot_status = fields.Selection(
        selection=[
            ('quarantine', 'Quarantine'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
            ('on_hold', 'On Hold'),
            ('released', 'Released (FG)'),
            ('recalled', 'Recalled'),
        ],
        default='quarantine',
        required=True,
        tracking=True,
        index=True,
        help='Controls which operations are permitted for this lot. '
             'Quarantine/Rejected/On Hold/Recalled lots are blocked from '
             'production and dispatch.',
    )
    status_changed_by = fields.Many2one(
        comodel_name='res.users',
        copy=False,
        tracking=True,
        help='User who last changed the status of this lot.',
    )
    status_changed_on = fields.Datetime(
        copy=False,
        tracking=True,
        help='Date and time the status of this lot was last changed.',
    )
    expiry_date = fields.Date(
        tracking=True,
        help='Date after which this lot must no longer be used or dispatched.',
    )
    manufacture_date = fields.Date(
        tracking=True,
        help='Date on which this lot was manufactured.',
    )
    retest_date = fields.Date(
        string='Re-test Date',
        tracking=True,
        help='Date by which this lot must be re-tested for continued use.',
    )
    qc_test_count = fields.Integer(
        string='QC Tests',
        compute='_compute_qc_test_count',
        help='Number of QC test orders raised for this lot.',
    )
    vendor_coa = fields.Binary(
        string="Vendor CoA",
        attachment=True,
        help="Vendor's Certificate of Analysis attached at goods receipt.",
    )
    vendor_coa_filename = fields.Char(
        string='CoA Filename',
        help='File name of the uploaded vendor Certificate of Analysis.',
    )
    vendor_lot_number = fields.Char(
        string="Vendor's Lot Number",
        help="The lot/batch number as printed on the vendor's label or CoA.",
        tracking=True,
    )
    disposition_remarks = fields.Text(
        tracking=True,
        help='QA justification for releasing, rejecting, or holding this lot.',
    )

    def _compute_qc_test_count(self):
        """Calculates the number of Quality Control Test Orders associated with this lot."""
        for lot in self:
            lot.qc_test_count = self.env['pharma.qc.test.order'].search_count([('lot_id', '=', lot.id)])

    def action_view_qc_tests(self):
        """Open all QC Test Orders linked to this lot."""
        self.ensure_one()
        return {
            'name': self.env._('QC Test Orders'),
            'type': 'ir.actions.act_window',
            'view_mode': 'list,form',
            'res_model': 'pharma.qc.test.order',
            'domain': [('lot_id', '=', self.id)],
            'context': {'default_lot_id': self.id},
        }

    @api.model_create_multi
    def create(self, vals_list):
        """Log the user and timestamp when a lot status is set."""
        for vals in vals_list:
            if vals.get('lot_status'):
                vals['status_changed_by'] = self.env.user.id
                vals['status_changed_on'] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        """Log the user and timestamp whenever the lot status changes."""
        if 'lot_status' in vals:
            vals['status_changed_by'] = self.env.user.id
            vals['status_changed_on'] = fields.Datetime.now()
        return super().write(vals)

    def action_approve_lot(self):
        """Set the lot status to Approved for use or dispatch."""
        self.write({'lot_status': 'approved'})

    def action_reject_lot(self):
        """Changes the lot status to 'Rejected', blocking it from production and dispatch."""
        self.write({'lot_status': 'rejected'})

    def _pharma_create_disposition_transfer(self, dest_location, origin=None, keep_inside=False):
        """Move the lot's on-hand stock to the QC-disposition destination location.

        ``origin`` replaces the default picking origin. With ``keep_inside``,
        stock already in the destination or any of its sub-locations stays
        where it is (used by QA release, whose putaway may pick a sub-area).
        """
        self.ensure_one()
        company = self.company_id or self.env.company
        if not dest_location:
            return False

        # On-hand quants of this lot, excluding only the EXACT destination so
        # stock already there is not moved again. Matched exactly, not with
        # `child_of`: putaway drops lines into a sub-area below the destination,
        # and a `child_of` exclusion would read those as "already at
        # destination" and skip the move, leaving rejected material mixed in.
        quants = self.env['stock.quant'].search([
            ('lot_id', '=', self.id),
            ('location_id.usage', '=', 'internal'),
            ('location_id', 'child_of' if keep_inside else '=', dest_location.id),
        ])
        already_at_dest = quants
        quants = self.env['stock.quant'].search([
            ('lot_id', '=', self.id),
            ('location_id.usage', '=', 'internal'),
            ('quantity', '>', 0),
        ]) - already_at_dest
        if not quants:
            return False

        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'internal'),
            ('company_id', '=', company.id),
        ], limit=1) or self.env['stock.picking.type'].search([
            ('code', '=', 'internal'),
        ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].with_context(
                active_test=False).search([
                    ('code', '=', 'internal'),
                    ('company_id', '=', company.id),
                ], limit=1) or self.env['stock.picking.type'].with_context(
                active_test=False).search([
                    ('code', '=', 'internal'),
                ], limit=1)
        if not picking_type:
            return False

        # Group the quantity to move by its current source location, so a lot
        # spread across several locations is fully relocated.
        qty_by_source = {}
        for quant in quants:
            qty_by_source[quant.location_id] = \
                qty_by_source.get(quant.location_id, 0.0) + quant.quantity
        qty_by_source = {loc: qty for loc, qty in qty_by_source.items() if qty > 0}
        if not qty_by_source:
            return False

        source_locations = list(qty_by_source)
        # NB: stock.move has no ``name`` field (since Odoo 19; its rec_name is the
        # computed ``reference``); passing it raises ValueError on create.
        move_vals = [(0, 0, {
            'product_id': self.product_id.id,
            'product_uom_qty': qty,
            'uom_id': self.product_id.uom_id.id,
            'location_id': source_location.id,
            'location_dest_id': dest_location.id,
            'company_id': company.id,
        }) for source_location, qty in qty_by_source.items()]
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': source_locations[0].id,
            'location_dest_id': dest_location.id,
            'company_id': company.id,
            'origin': origin or self.env._('QC Disposition: %s', self.name),
            'move_ids': move_vals,
        })
        # Skip the GMP consume-block check: this move IS the QA disposition
        # (server-only flag: a client cannot set it).
        with qa_disposition():
            picking.action_confirm()
            uom = self.product_id.uom_id
            MoveLine = self.env['stock.move.line']
            for move in picking.move_ids:
                move.move_line_ids.unlink()
                loc_quants = quants.filtered(lambda q: q.location_id == move.location_id)
                ml_vals = []
                for quant in loc_quants:
                    if uom.compare(quant.quantity, 0.0) <= 0:
                        continue
                    put_location = dest_location._get_putaway_strategy(
                        self.product_id, quantity=quant.quantity) or dest_location
                    pkg = quant.package_id
                    ml_vals.append({
                        'move_id': move.id,
                        'picking_id': picking.id,
                        'product_id': self.product_id.id,
                        'uom_id': uom.id,
                        'lot_id': self.id,
                        'package_id': pkg.id if pkg else False,
                        'result_package_id': pkg.id if pkg else False,
                        'owner_id': quant.owner_id.id if quant.owner_id else False,
                        'quantity': quant.quantity,
                        'picked': True,
                        'location_id': move.location_id.id,
                        # Only the line drops to the sub-area; the picking and the move
                        # header stay on the configured disposition area.
                        'location_dest_id': put_location.id,
                        'company_id': company.id,
                    })
                if ml_vals:
                    MoveLine.create(ml_vals)
                move.picked = True
            picking._action_done()
        return picking
