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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'wm_recycling')
class TestSortedBatchInput(TransactionCase):
    """Input quantity of an order on a batch that is already sorted."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.location = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        category = cls.env['wm.waste.category'].create({'name': 'Sorted Plastic', 'code': 'SPLAS'})
        cls.product = cls.env['product.template'].create({
            'name': 'Sorted bottles',
            'is_waste_material': True,
            'is_storable': True,
            'wm_waste_category_id': category.id,
        }).product_variant_id
        cls.batch = cls.env['waste.batch'].create({
            'name': 'WB/TEST/SORTED',
            'warehouse_id': cls.location.warehouse_id.id,
            'location_id': cls.location.id,
            'category_id': category.id,
            'line_ids': [(0, 0, {'product_id': cls.product.id, 'quantity': 150.0})],
        })
        cls.batch.with_context(skip_inspection_check=True).action_receive_batch()

    def _order(self):
        return self.env['recycling.order'].create({
            'waste_batch_id': self.batch.id,
            'product_id': self.product.id,
            'line_ids': [(0, 0, {
                'product_id': self.product.id,
                'uom_id': self.product.uom_id.id,
                'recovered_qty': 140.0,
                'dest_location_id': self.location.id,
            })],
        })

    def _sort_in_place(self):
        self.batch.line_ids.sorted_qty = 150.0
        self.batch.write({'status': 'sorted', 'sorting_status': 'sorted'})

    def test_sorted_in_place_can_be_recycled(self):
        self._sort_in_place()
        order = self._order()
        self.assertEqual(order.input_qty, 150.0)
        order.action_confirm()
        self.assertEqual(order.input_qty, 150.0, "Confirming must not lose the quantity of the batch")
        order.action_start()
        order.action_done()
        self.assertEqual(order.state, 'done')
        self.assertEqual(order.input_qty, 150.0)
        self.assertEqual(self.batch.status, 'recycled')

    def test_cancelled_order_can_be_replaced(self):
        self._sort_in_place()
        order = self._order()
        order.action_confirm()
        order.action_cancel()
        self.assertEqual(self._order().input_qty, 150.0)

    def test_split_batch_has_nothing_left(self):
        self._sort_in_place()
        self.env['waste.batch'].create({
            'name': 'WB/TEST/SORTED/CHILD',
            'parent_batch_id': self.batch.id,
            'warehouse_id': self.location.warehouse_id.id,
            'location_id': self.location.id,
            'category_id': self.batch.category_id.id,
            'line_ids': [(0, 0, {'product_id': self.product.id, 'quantity': 150.0})],
        })
        order = self._order()
        self.assertEqual(order.input_qty, 0.0)
        order.action_confirm()
        order.action_start()
        with self.assertRaises(UserError):
            order.action_done()
