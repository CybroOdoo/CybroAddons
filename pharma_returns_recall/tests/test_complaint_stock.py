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
from odoo.exceptions import UserError
from odoo.tests import tagged

from ..models.complaint_stock import (
    coa_check_verdict, dispose_location, recalled_location, recalled_location_for_lot,
    release_location_for_product, reserve_sample_issues, retention_check_issues,
    return_lot_from_deliveries,
)
from .common import PharmaReturnsRecallCommon


@tagged('post_install', '-at_install')
class TestComplaintStock(PharmaReturnsRecallCommon):
    """Stock helpers shared by complaints and recalls."""

    def _quantity(self, lot, location, package=None):
        """On-hand quantity of ``lot`` in ``location`` (optionally in ``package``)."""
        domain = [('lot_id', '=', lot.id), ('location_id', '=', location.id)]
        if package is not None:
            domain.append(('package_id', '=', package.id))
        return sum(self.env['stock.quant'].search(domain).mapped('quantity'))

    def _packaged_delivery(self, lot, qty):
        """Done delivery of ``qty`` of ``lot`` shipped in a package."""
        package = self.env['stock.package'].create({'name': 'PKG-RR-TEST'})
        self.env['stock.quant']._update_available_quantity(
            lot.product_id, self.stock_location, qty, lot_id=lot, package_id=package)
        picking = self.env['stock.picking'].create({
            'partner_id': self.customer.id,
            'picking_type_id': self.outgoing_type.id,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
            'move_ids': [(0, 0, {
                'product_id': lot.product_id.id,
                'product_uom_qty': qty,
                'product_uom': lot.product_id.uom_id.id,
                'location_id': self.stock_location.id,
                'location_dest_id': self.customer_location.id,
            })],
        })
        picking.action_confirm()
        move = picking.move_ids
        move.move_line_ids.unlink()
        self.env['stock.move.line'].create({
            'move_id': move.id,
            'picking_id': picking.id,
            'product_id': lot.product_id.id,
            'product_uom_id': lot.product_id.uom_id.id,
            'lot_id': lot.id,
            'quantity': qty,
            'package_id': package.id,
            'result_package_id': package.id,
            'picked': True,
            'location_id': self.stock_location.id,
            'location_dest_id': self.customer_location.id,
        })
        move.picked = True
        picking._action_done()
        return picking, package

    def test_01_return_is_capped_by_delivered_quantity(self):
        """Only the delivered quantity comes back on a return; the rest on a plain receipt."""
        delivery = self.create_outgoing_delivery(self.tablet, self.released_lot, qty=10.0)
        returns, pickings = return_lot_from_deliveries(
            self.env, self.released_lot, self.customer, 15.0,
            self.quarantine_location, self.incoming_type, 'RR-TEST')
        self.assertEqual(len(returns), 1)
        self.assertEqual(returns.return_id, delivery)
        self.assertEqual(returns.state, 'done')
        self.assertEqual(sum(returns.move_ids.mapped('quantity')), 10.0)
        self.assertEqual(len(pickings), 2)
        self.assertEqual((pickings - returns).state, 'done')
        self.assertEqual(self._quantity(self.released_lot, self.quarantine_location), 15.0)
        # Nothing left to return: everything comes on a plain receipt.
        returns, pickings = return_lot_from_deliveries(
            self.env, self.released_lot, self.customer, 2.0,
            self.quarantine_location, self.incoming_type, 'RR-TEST-2')
        self.assertFalse(returns)
        self.assertEqual(len(pickings), 1)

    def test_02_full_package_return_leaves_the_customer(self):
        """A package returned in full comes back as the same package."""
        delivery, package = self._packaged_delivery(self.released_lot, 8.0)
        self.assertEqual(self._quantity(self.released_lot, self.customer_location, package), 8.0)
        returns, _pickings = return_lot_from_deliveries(
            self.env, self.released_lot, self.customer, 8.0,
            self.quarantine_location, self.incoming_type, 'RR-PKG')
        line = returns.move_line_ids
        self.assertEqual(returns.return_id, delivery)
        self.assertEqual(line.package_id, package)
        self.assertEqual(line.result_package_id, package)
        self.assertEqual(self._quantity(self.released_lot, self.customer_location, package), 0.0)
        self.assertEqual(self._quantity(self.released_lot, self.quarantine_location, package), 8.0)

    def test_03_partial_package_return_unpacks_the_goods(self):
        """Part of a package comes back out of the package."""
        _delivery, package = self._packaged_delivery(self.released_lot, 8.0)
        returns, _pickings = return_lot_from_deliveries(
            self.env, self.released_lot, self.customer, 3.0,
            self.quarantine_location, self.incoming_type, 'RR-PKG-PART')
        line = returns.move_line_ids
        self.assertEqual(line.quantity, 3.0)
        self.assertEqual(line.package_id, package)
        self.assertFalse(line.result_package_id)
        self.assertEqual(self._quantity(self.released_lot, self.customer_location, package), 5.0)
        self.assertEqual(self._quantity(self.released_lot, self.quarantine_location), 3.0)

    def test_04_reserve_sample_and_retention_issues(self):
        """Missing reserve samples and the CoA check steps are listed in order."""
        blocked = self.released_lot.copy({'name': 'LOT-HOLD-001', 'lot_status': 'quarantine'})
        issues = reserve_sample_issues(self.env, self.released_lot | blocked)
        self.assertEqual(len(issues), 2)
        self.assertIn(self.released_lot.name, issues[0])
        self.assertIn(blocked.name, issues[1])
        self.assertEqual(retention_check_issues(
            self.env, self.released_lot, False, False, 'genuine', 'R', 'Final'), [])
        self.assertEqual(len(retention_check_issues(
            self.env, self.released_lot, False, False, 'not_genuine', 'R', 'Final')), 1)
        issues = retention_check_issues(
            self.env, self.released_lot, False, False, False, 'REC-1', 'Final')
        self.assertIn('REC-1', issues[-2])
        self.assertEqual(issues[-1], 'Final')
        withdrawal = self.env['pharma.retention.withdrawal']
        issues = retention_check_issues(
            self.env, self.released_lot, withdrawal.new({}), False, False, 'R', 'Final')
        self.assertEqual(len(issues), 2)

    def test_05_coa_check_verdict(self):
        """The verdict needs results for every parameter; any failure is genuine."""
        with self.assertRaises(UserError):
            coa_check_verdict(self.env, self.env['pharma.retention.check.line'])
        recall = self.env['pharma.recall'].create({
            'cause': 'other', 'other_cause': 'CoA', 'reason': 'CoA verdict',
        })
        Line = self.env['pharma.retention.check.line']
        pending = Line.create({
            'recall_id': recall.id, 'parameter': 'Assay',
            'expected_min': 95.0, 'expected_max': 105.0,
        })
        with self.assertRaises(UserError):
            coa_check_verdict(self.env, pending)
        pending.retest_value = 99.0
        self.assertEqual(coa_check_verdict(self.env, pending)[0], 'not_genuine')
        failing = Line.create({
            'recall_id': recall.id, 'parameter': 'Dissolution',
            'expected_min': 80.0, 'expected_max': 100.0,
        })
        failing.retest_value = 50.0
        verdict, failed = coa_check_verdict(self.env, pending | failing)
        self.assertEqual(verdict, 'genuine')
        self.assertEqual(failed, failing)

    def test_06_recalled_locations(self):
        """The recalled location is found and stored; storage classes pick their own area."""
        self.company.pharma_recalled_location_id = False
        loc = recalled_location(self.env, self.company)
        self.assertTrue(loc)
        self.assertEqual(self.company.pharma_recalled_location_id, loc)
        cold = self.env.ref('pharma_distribution.storage_category_cold')
        vaccine = self.env['product.product'].create({
            'name': 'Test Vaccine', 'type': 'consu', 'is_storable': True,
            'tracking': 'lot', 'storage_category_id': cold.id,
        })
        lot = self.env['stock.lot'].create({
            'name': 'LOT-VAC-RR', 'product_id': vaccine.id, 'company_id': self.company.id,
        })
        self.assertEqual(recalled_location_for_lot(self.env, self.company, lot),
                         self.env.ref('pharma_returns_recall.stock_location_recalled_cold'))
        self.assertEqual(recalled_location_for_lot(self.env, self.company, self.released_lot), loc)
        disposal = self.warehouse.sudo()._get_or_create_dispose_location()
        self.assertEqual(dispose_location(self.env, self.warehouse), disposal)

    def test_07_release_location_follows_storage_class(self):
        """Released stock goes to a saleable area of the storage class, never to quarantine."""
        category = self.env['stock.storage.category'].create({'name': 'RR Test Class'})
        self.env['stock.location'].create({
            'name': 'AA Quarantine Class Area', 'usage': 'internal',
            'location_id': self.stock_location.id, 'storage_category_id': category.id,
        })
        area = self.env['stock.location'].create({
            'name': 'ZZ Class Area', 'usage': 'internal',
            'location_id': self.stock_location.id, 'storage_category_id': category.id,
        })
        product = self.env['product.product'].create({
            'name': 'Test Class Product', 'type': 'consu', 'is_storable': True,
            'storage_category_id': category.id,
        })
        self.assertEqual(release_location_for_product(self.env, product, self.warehouse), area)
        self.assertEqual(release_location_for_product(self.env, self.tablet, self.warehouse),
                         self.stock_location)
