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
import base64

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestStockPickingQa(PharmaReturnsRecallCommon):
    """QA restock gates, QA reject disposal and destruction of sales returns."""

    def _validated_return(self, delivery, lot, qty, return_type='damaged'):
        """Return ``qty`` of ``lot`` from ``delivery`` and validate it."""
        ret = delivery.sudo()._create_return()
        ret.sudo().write({
            'pharma_return_type': return_type,
            'pharma_return_reason': 'Returned by the pharmacy',
        })
        ret.sudo().action_confirm()
        for move in ret.move_ids:
            move.move_line_ids.sudo().unlink()
            self.env['stock.move.line'].sudo().create({
                'move_id': move.id,
                'picking_id': ret.id,
                'product_id': lot.product_id.id,
                'product_uom_id': lot.product_id.uom_id.id,
                'lot_id': lot.id,
                'quantity': qty,
                'picked': True,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
                'company_id': ret.company_id.id,
            })
            move.picked = True
        ret.button_validate()
        return ret

    def test_01_sales_return_lands_in_quarantine_with_deviation(self):
        """A validated sales return lands in Returns Quarantine with an open deviation."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        ret = self._validated_return(delivery, self.released_lot, 5.0)
        self.assertEqual(ret.state, 'done')
        self.assertEqual(ret.location_dest_id, self.quarantine_location)
        self.assertTrue(ret._pharma_return_to_quarantine())
        self.assertEqual(ret.pharma_deviation_id.classification, 'major')
        self.assertIn(ret.name, ret.pharma_deviation_id.description)
        action = ret.action_view_pharma_deviation()
        self.assertEqual(action['res_id'], ret.pharma_deviation_id.id)
        self.assertFalse(delivery.action_view_pharma_deviation())
        self.assertEqual(ret.action_view_pharma_credit_note()['res_model'], 'account.move')

    def test_02_fully_returned_delivery_is_flagged(self):
        """A delivery returned in full is Fully Returned and found by search."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=4.0)
        partial = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=4.0)
        self._validated_return(delivery, self.released_lot, 4.0)
        self._validated_return(partial, self.released_lot, 1.0)
        delivery.invalidate_recordset(['pharma_fully_returned'])
        self.assertTrue(delivery.pharma_fully_returned)
        self.assertFalse(partial.pharma_fully_returned)
        Picking = self.env['stock.picking']
        self.assertIn(delivery, Picking.search([('pharma_fully_returned', '=', True)]))
        self.assertNotIn(partial, Picking.search([('pharma_fully_returned', '=', True)]))
        self.assertIn(partial, Picking.search([('pharma_fully_returned', '!=', True)]))
        with self.assertRaises(NotImplementedError):
            Picking._search_pharma_fully_returned('in', [True])

    def test_03_restock_requires_qa_and_a_single_decision(self):
        """Only QA restocks, and only once."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=5.0)
        ret = self._validated_return(delivery, self.released_lot, 5.0)
        with self.assertRaises(AccessError):
            ret.with_user(self.role_user).action_pharma_qa_restock()
        ret.with_user(self.qa_user).action_pharma_qa_restock()
        self.assertEqual(ret.pharma_qa_decision, 'restock')
        self.assertEqual(ret.pharma_qa_user_id, self.qa_user)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            self.tablet, self.quarantine_location, lot_id=self.released_lot, strict=True), 0.0)
        with self.assertRaises(UserError):
            ret.with_user(self.qa_user).action_pharma_qa_restock()

    def test_04_restock_rejects_near_expiry_and_rejected_batches(self):
        """Near-expiry and rejected batches cannot be restocked."""
        delivery = self.create_outgoing_delivery(self.tablet, self.near_expiry_lot, qty=3.0)
        ret = self._validated_return(delivery, self.near_expiry_lot, 3.0, 'near_expiry')
        with self.assertRaises(ValidationError):
            ret.with_user(self.qa_user).action_pharma_qa_restock()
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=3.0)
        ret = self._validated_return(delivery, self.released_lot, 3.0)
        self.released_lot.lot_status = 'rejected'
        with self.assertRaises(ValidationError):
            ret.with_user(self.qa_user).action_pharma_qa_restock()
        self.assertEqual(ret.pharma_qa_decision, 'pending')

    def test_05_cold_chain_return_needs_logger_file(self):
        """A cold-chain product cannot be decided on without its temperature log."""
        vaccine = self.env['product.product'].create({
            'name': 'Test Cold Vaccine',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
        })
        lot = self.env['stock.lot'].create({
            'name': 'LOT-VAC-001',
            'product_id': vaccine.id,
            'company_id': self.company.id,
            'lot_status': 'released',
        })
        delivery = self.create_outgoing_delivery(vaccine, lot, qty=2.0)
        ret = self._validated_return(delivery, lot, 2.0)
        with self.assertRaises(ValidationError):
            ret.with_user(self.qa_user).action_pharma_qa_restock()
        ret.pharma_temperature_history_attachment = base64.b64encode(b'2-8C log').decode()
        ret.with_user(self.qa_user).action_pharma_qa_restock()
        self.assertEqual(ret.pharma_qa_decision, 'restock')

    def test_06_reject_disposes_and_destroys_returned_stock(self):
        """QA Reject moves the return to Disposal; the destruction wizard destroys it."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=6.0)
        ret = self._validated_return(delivery, self.released_lot, 6.0)
        with self.assertRaises(UserError):
            ret.with_user(self.qa_user).action_open_destruction_wizard()
        self.close_deviation(ret.pharma_deviation_id, 'reject')
        self.assertEqual(ret.pharma_qa_decision, 'dispose')
        disposal = self.warehouse.sudo()._get_or_create_dispose_location()
        Quant = self.env['stock.quant']
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 6.0)
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, self.quarantine_location, lot_id=self.released_lot), 0.0)
        with self.assertRaises(UserError):
            ret._pharma_dispose_returned_stock()

        action = ret.with_user(self.qa_user).action_open_destruction_wizard()
        wizard = self.env['pharma.destruction.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.line_ids.quantity, 6.0)
        wizard.with_user(self.qa_user).write({
            'destruction_method': 'incineration',
            'witness_id': self.qa_user.id,
            'certificate': base64.b64encode(b'cert-pdf').decode(),
            'certificate_filename': 'cert.pdf',
        })
        wizard.with_user(self.qa_user).action_confirm_destruction()
        self.assertTrue(ret.pharma_destroyed)
        self.assertEqual(ret.pharma_destruction_method, 'incineration')
        self.assertEqual(Quant._get_available_quantity(
            self.tablet, disposal, lot_id=self.released_lot), 0.0)
        self.assertEqual(ret.pharma_destruction_picking_count, len(ret.pharma_destruction_picking_ids))
        view = ret.action_view_pharma_destruction_pickings()
        self.assertEqual(view['res_model'], 'stock.picking')
        with self.assertRaises(UserError):
            ret.with_user(self.qa_user).action_open_destruction_wizard()

    def test_07_saleable_and_release_locations(self):
        """Returns release to the warehouse stock when the product has no storage class."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=1.0)
        self.assertEqual(delivery._get_saleable_stock_location(), self.stock_location)
        self.assertEqual(delivery._get_release_destination_location(self.tablet),
                         self.stock_location)
        self.assertEqual(delivery._get_returns_quarantine_location(), self.quarantine_location)

    def test_08_demo_return_helper_validates_a_quarantined_return(self):
        """The demo loader's return helper books a validated return with a deviation."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=7.0)
        demo = self.env['pharma.returns.demo']
        ret = demo._return(delivery, self.released_lot, 4.0, 'damaged', 'Wet cartons')
        self.assertEqual(ret.state, 'done')
        self.assertEqual(ret.pharma_return_type, 'damaged')
        self.assertEqual(ret.move_line_ids.quantity, 4.0)
        self.assertEqual(ret.location_dest_id, self.quarantine_location)
        self.assertTrue(ret.pharma_deviation_id)
