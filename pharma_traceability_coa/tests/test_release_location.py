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
from odoo.tests import tagged

from .common import PharmaTraceabilityCommon


@tagged('post_install', '-at_install')
class TestReleaseLocation(PharmaTraceabilityCommon):
    """QA release moves the released lot to the location of its Storage Class."""

    @classmethod
    def setUpClass(cls):
        """A warehouse, an output area the batch lands in and a cold class with its area."""
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.output = cls.env['stock.location'].create({
            'name': 'Production Output', 'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id})
        cls.cold_class = cls.env['stock.storage.category'].create({'name': 'Release Cold'})
        cls.cold_area = cls.env['stock.location'].create({
            'name': 'Cold Room', 'usage': 'internal', 'location_id': cls.stock.id,
            'storage_category_id': cls.cold_class.id})

    def _release(self, location, storage_class=None):
        """Queue and release a batch whose produced lot (10 units) sits in ``location``."""
        self.tablet_tmpl.storage_category_id = storage_class
        release = self.queued_release()
        Quant = self.env['stock.quant']
        lot = release.lot_id
        for quant in Quant.search([('lot_id', '=', lot.id), ('location_id.usage', '=', 'internal')]):
            Quant._update_available_quantity(self.tablet, quant.location_id, -quant.quantity, lot_id=lot)
        Quant._update_available_quantity(self.tablet, location, 10.0, lot_id=lot)
        release.with_user(self.qa_user).action_confirm()
        return release

    def _qty(self, lot, location):
        """On-hand quantity of the lot in exactly ``location``."""
        return sum(self.env['stock.quant'].search([
            ('lot_id', '=', lot.id), ('location_id', '=', location.id)]).mapped('quantity'))

    def test_moves_to_storage_class_location(self):
        """A product with a Storage Class goes to the location of that class."""
        release = self._release(self.output, self.cold_class)
        self.assertEqual(self._qty(release.lot_id, self.cold_area), 10.0)
        self.assertEqual(self._qty(release.lot_id, self.output), 0.0)
        picking = self.env['stock.picking'].search([('origin', '=', 'QA Release: %s' % release.name)])
        self.assertEqual(picking.state, 'done')
        self.assertTrue(any(self.cold_area.complete_name in (m.body or '')
                            for m in release.production_id.message_ids))

    def test_no_storage_class_goes_to_warehouse(self):
        """Without a Storage Class the lot goes to the warehouse stock location."""
        release = self._release(self.output)
        self.assertEqual(self._qty(release.lot_id, self.stock), 10.0)
        self.assertEqual(self._qty(release.lot_id, self.output), 0.0)

    def test_class_without_location_goes_to_warehouse(self):
        """A Storage Class no location provides falls back to the warehouse stock."""
        other_class = self.env['stock.storage.category'].create({'name': 'Unused Class'})
        release = self._release(self.output, other_class)
        self.assertEqual(self._qty(release.lot_id, self.stock), 10.0)

    def test_stock_already_in_place_stays(self):
        """Stock already inside the destination is not moved again."""
        release = self._release(self.cold_area, self.cold_class)
        self.assertEqual(self._qty(release.lot_id, self.cold_area), 10.0)
        self.assertFalse(self.env['stock.picking'].search([('origin', '=', 'QA Release: %s' % release.name)]))

    def test_no_stock_no_transfer(self):
        """A release with nothing on hand creates no transfer."""
        self.tablet_tmpl.storage_category_id = self.cold_class
        release = self.queued_release()
        Quant = self.env['stock.quant']
        for quant in Quant.search([('lot_id', '=', release.lot_id.id), ('location_id.usage', '=', 'internal')]):
            Quant._update_available_quantity(self.tablet, quant.location_id, -quant.quantity, lot_id=release.lot_id)
        release.with_user(self.qa_user).action_confirm()
        self.assertEqual(release.state, 'released')
        self.assertFalse(self.env['stock.picking'].search([('origin', '=', 'QA Release: %s' % release.name)]))

