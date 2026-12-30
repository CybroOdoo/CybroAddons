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
from odoo import models
from odoo.exceptions import UserError
from .qa_disposition import is_qa_disposition


class StockPicking(models.Model):
    """Extends stock.picking to enforce GMP lot quarantine on goods receipt."""
    _inherit = 'stock.picking'

    def _pharma_transit_on_shipment(self):
        """True while a shipment validates this delivery: the shipment then
        carries the transit loggers and their readings, so the cold chain
        gates of the delivery itself do not apply. Dispatch overrides it."""
        return False

    def _pharma_return_to_quarantine(self):
        """True for a customer return received into returns quarantine: QA
        decides on the goods there, so receipt gates do not apply. Returns
        & Recall overrides it."""
        return False

    def _pharma_ships_by_shipment(self):
        """True for a customer delivery that leaves on a shipment, which
        carries its loggers and validates it at dispatch. Dispatch overrides it."""
        return False

    def _pharma_on_the_road(self):
        """True while the validated delivery is still travelling on its
        shipment: transit logger readings are still accepted. Dispatch
        overrides it."""
        return False

    def _pharma_transit_loggers(self):
        """Loggers travelling with the delivery on its shipment, if any."""
        return False

    def _pharma_record_transit_readings(self, readings):
        """Hands the transit readings of this delivery (dicts with read_on,
        value, logger_id) to its shipment. Dispatch overrides it."""
        return False

    def _action_done(self):
        """Force quarantine status on all lots received via incoming shipments."""
        if not is_qa_disposition():
            for picking in self:
                if picking.picking_type_id.code != 'incoming':
                    self._check_pharma_lot_status(picking)
                company = picking.company_id or self.env.company
                if company.pharma_enforce_storage_class:
                    self._check_pharma_storage_class(picking)

        result = super()._action_done()

        for picking in self:
            if picking.picking_type_id.code == 'incoming':
                lines = self.env['stock.move.line'].search([('picking_id', '=', picking.id), ('state', '=', 'done')])
                lots = lines.mapped('lot_id')
                lots_to_quarantine = lots.filtered(
                    lambda lot: not lot.lot_status or lot.lot_status == 'quarantine'
                )
                if lots_to_quarantine:
                    lots_to_quarantine.write({'lot_status': 'quarantine'})
                    msg = self.env._('GMP: %d lot(s) automatically set to Quarantine on receipt validation.', len(lots_to_quarantine))
                    picking.message_post(body=msg)
        return result

    @staticmethod
    def _check_pharma_lot_status(picking):
        """Block picking lots whose pharma status is not approved or released."""
        BLOCKED = {'quarantine', 'rejected', 'on_hold', 'recalled'}
        STATUS_LABEL = {
            'quarantine': 'Quarantine',
            'rejected':   'Rejected',
            'on_hold':    'On Hold',
            'recalled':   'Recalled',
        }
        for line in picking.move_line_ids:
            lot = line.lot_id
            if lot and lot.lot_status in BLOCKED:
                raise UserError(picking.env._(
                    'GMP Violation: Lot/Batch \'%(lot)s\' (%(product)s) '
                    'has status \'%(status)s\' and cannot be used in this operation.\n\n'
                    'Release the lot from the Quarantine Queue before proceeding.',
                    lot=lot.name,
                    product=lot.product_id.display_name,
                    status=STATUS_LABEL.get(lot.lot_status, lot.lot_status),
                ))

    @staticmethod
    def _check_pharma_storage_class(picking):
        """Block move lines landing a classified material in a wrong storage area."""
        for line in picking.move_line_ids:
            required = line.product_id.storage_category_id
            destination = line.location_dest_id
            if not required or destination.usage != 'internal':
                continue
            if required not in destination._pharma_storage_categories():
                raise UserError(picking.env._(
                    "GMP Violation: %(product)s requires storage class "
                    "'%(required)s', but '%(location)s' does not provide it.\n\n"
                    "Move the line to a location under the %(required)s area, or "
                    "correct the Storage Class on the product.",
                    product=line.product_id.display_name,
                    required=required.name,
                    location=destination.complete_name,
                ))

    def _prepare_return_picking_default_values(self):
        """Build default values for a draft return picking in Odoo 19."""
        self.ensure_one()
        return self.env['stock.return.picking'].sudo()._prepare_picking_default_values_based_on(self)

    def _create_return(self):
        """Create a draft return picking with draft moves for this picking.

        Provides the Odoo 20 ``stock.picking._create_return()`` interface on Odoo 19
        while keeping the picking and its moves in ``draft`` state so callers can
        filter/unlink moves and assign lot-level move lines before confirmation.
        """
        self.ensure_one()
        ReturnWizard = self.env['stock.return.picking'].sudo()
        wizard = ReturnWizard.create({'picking_id': self.id})
        for return_move in wizard.product_return_moves:
            stock_move = return_move.move_id
            if not stock_move or stock_move.state == 'cancel' or stock_move.location_dest_usage == 'inventory':
                continue
            quantity = stock_move.quantity
            for move in stock_move.move_dest_ids:
                if not move.origin_returned_move_id or move.origin_returned_move_id != stock_move:
                    continue
                quantity -= move.quantity
            return_move.quantity = stock_move.product_uom.round(max(0.0, quantity))
        for return_move in wizard.product_return_moves:
            return_move.move_id.move_dest_ids.filtered(
                lambda m: m.state not in ('done', 'cancel')
            )._do_unreserve()
        new_picking = self.copy(self._prepare_return_picking_default_values())
        new_picking.user_id = False
        new_picking.message_post_with_source(
            'mail.message_origin_link',
            render_values={'self': new_picking, 'origin': self},
            subtype_xmlid='mail.mt_note',
        )
        for return_line in wizard.product_return_moves:
            return_line._process_line(new_picking)
        return new_picking
