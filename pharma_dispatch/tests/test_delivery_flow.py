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

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged

from .common import PharmaDispatchCommon


@tagged('post_install', '-at_install')
class TestDeliveryFlow(PharmaDispatchCommon):
    """Temperature classes, the delivery split per class, and how packed
    deliveries fill shipments (automatically, by hand, split)."""

    def _auto_off(self):
        self.env = self.env(context=dict(self.env.context, pharma_no_auto_shipment=True))

    def _auto(self):
        """Packed deliveries go on shipments by themselves from here on."""
        self.env = self.env(context=dict(self.env.context, pharma_no_auto_shipment=False))

    # ------------------------------------------------------------------
    # Temperature classes
    # ------------------------------------------------------------------
    def test_class_range_must_fit_inside_product_range(self):
        Product = self.env['product.template'].sudo()
        wide = Product.create({'name': 'Stable to 10', 'is_storage': True,
                               'min_temperature': 2.0, 'max_temperature': 10.0,
                               'storage_category_id': self.cold_class.id})
        self.assertEqual(wide._pharma_temperature_range(), (2.0, 10.0))
        for low, high in ((2.0, 5.0), (5.0, 8.0)):
            with self.assertRaisesRegex(ValidationError, 'lies inside the product range'):
                Product.create({'name': 'Narrow %s-%s' % (low, high), 'is_storage': True,
                                'min_temperature': low, 'max_temperature': high,
                                'storage_category_id': self.cold_class.id})
        # A class that needs its own range is added for such products.
        narrow_class = self.env['stock.storage.category'].sudo().create({
            'name': 'Cold 2–5',
            'pharma_temp_min': 2.0, 'pharma_temp_max': 5.0})
        narrow = Product.create({'name': 'Narrow', 'is_storage': True,
                                 'min_temperature': 2.0, 'max_temperature': 5.0,
                                 'storage_category_id': narrow_class.id})
        self.assertEqual(narrow.storage_category_id.pharma_range_display, '2–5 °C')
        # Widening a class beyond one of its products is refused too.
        with self.assertRaisesRegex(ValidationError, 'lies inside the product range'):
            narrow_class.pharma_temp_max = 6.0
        narrow_class.pharma_temp_max = 5.0
        with self.assertRaisesRegex(ValidationError, 'below its maximum'):
            narrow_class.pharma_temp_min = 7.0
        # Without its own range, a product takes the range of its class.
        self.assertEqual(self.ambient.product_tmpl_id._pharma_temperature_range(), (15.0, 25.0))

    def test_deliveries_split_per_class(self):
        """One delivery per class, whatever the number of lines and product ranges."""
        out = self.warehouse.out_type_id
        moves = self.env['stock.move'].create([{
            'product_id': product.id, 'product_uom_qty': 2, 'product_uom': product.uom_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customers.id,
            'picking_type_id': out.id, 'partner_id': self.customer.id,
        } for product in (self.cold, self.ambient, self.cool, self.ambient)])
        moves._action_confirm()
        pickings = moves.exists().picking_id  # the two tablet moves merge
        self.assertEqual(len(pickings), 2)
        by_class = {p.pharma_storage_class_id: p for p in pickings}
        self.assertEqual(by_class[self.cold_class].move_ids.product_id, self.cold | self.cool,
                         'products of different ranges share their class delivery')
        self.assertEqual(by_class[self.ambient_class].move_ids.product_id, self.ambient)
        self.assertTrue(by_class[self.cold_class].pharma_cold_chain)
        self.assertFalse(by_class[self.ambient_class].pharma_cold_chain)

    def test_class_range_set_later_updates_deliveries(self):
        """A delivery made while its products' class had no range gets the
        class once the range is set (fresh install: the class ranges are
        written after the deliveries of earlier modules exist)."""
        # Classes and products are set up by an administrator.
        late_class = self.env['stock.storage.category'].sudo().create(
            {'name': 'Cold (range set later)'})
        product = self.env['product.product'].sudo().create({
            'name': 'Late Vial', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': late_class.id})
        self._released_stock(product, 'LATE-01', 10)
        picking = self._delivery([(product, 2)], pack=False)
        self.assertFalse(picking.pharma_storage_class_id)
        late_class.sudo().write({'pharma_temp_min': 2, 'pharma_temp_max': 8})
        self.assertEqual(picking.pharma_storage_class_id, late_class)
        self.assertTrue(picking.pharma_cold_chain)

    def test_mixed_delivery_is_flagged(self):
        picking = self._delivery([(self.cold, 2), (self.ambient, 2)], box_type=self.box_type)
        self.assertTrue(picking.pharma_mixed_classes)
        self.assertFalse(picking.pharma_storage_class_id)
        shipment = self._created_shipment(picking)
        self.assertIn('mix products of several temperature classes', shipment.ready_issues)

    # ------------------------------------------------------------------
    # Automatic filling
    # ------------------------------------------------------------------
    def test_packed_delivery_joins_the_customer_shipment(self):
        """The first packed delivery of a customer gets a draft shipment; the
        customer's next packed deliveries join it automatically."""
        self._auto()
        first = self._delivery([(self.ambient, 5)], pack=False)
        self.assertFalse(first.pharma_shipment_id, 'not packed yet: no shipment')
        self._pack(first)
        shipment = first.pharma_shipment_id
        self.assertTrue(shipment.auto_created)
        self.assertEqual(shipment.partner_id, self.customer)
        self.assertEqual(shipment.line_ids.lot_id, self.lot_c)
        # The same customer's next delivery joins the same draft shipment.
        cold = self._delivery([(self.cold, 150)])
        self.assertEqual(cold.pharma_shipment_id, shipment)
        self.assertEqual(shipment.delivery_ids.picking_id, first | cold)
        self.assertEqual(len(shipment.line_ids), 3, 'the batches stay as detail lines')
        self.assertTrue(shipment.temperature_controlled)
        # Another customer's delivery gets its own shipment and cannot be added.
        other = self._delivery([(self.ambient, 5)], partner=self.other_customer)
        self.assertTrue(other.pharma_shipment_id)
        self.assertNotEqual(other.pharma_shipment_id, shipment)
        with self.assertRaisesRegex(UserError, 'serves one customer address'):
            shipment.picking_ids = [Command.link(other.id)]
        shipment.invalidate_recordset(['picking_ids'])
        # A delivery taken off stays free: it does not join again.
        shipment.picking_ids = [Command.unlink(cold.id)]
        cold.move_line_ids[:1].quantity -= 1
        self.assertFalse(cold.pharma_shipment_id)

    def test_auto_join_only_draft_shipments(self):
        """Once the customer's shipment is ready, a new packed delivery gets a
        new draft shipment."""
        self._auto()
        first = self._delivery([(self.ambient, 5)])
        shipment = first.pharma_shipment_id
        self._loaded(shipment)
        self.assertEqual(shipment.state, 'ready')
        later = self._delivery([(self.ambient, 5)])
        self.assertTrue(later.pharma_shipment_id.auto_created)
        self.assertNotEqual(later.pharma_shipment_id, shipment)
        self.assertEqual(later.pharma_shipment_id.state, 'draft')

    def test_auto_join_prefers_the_same_order(self):
        """With several draft shipments for the customer, a packed delivery
        joins the one carrying its sales order (found through the stock
        reference, Odoo's procurement group), else the oldest."""
        reference = self.env['stock.reference'].sudo().create({'name': 'SO-JOIN'})
        oldest = self._empty_shipment()
        ordered = self._delivery([(self.ambient, 5)], pack=False)
        ordered.sudo().move_ids.reference_ids = reference
        self._pack(ordered)
        by_order = self._shipment_from(ordered)
        self._auto()
        same_order = self._delivery([(self.ambient, 2)], pack=False)
        same_order.sudo().move_ids.reference_ids = reference
        self._pack(same_order)
        self.assertEqual(same_order.pharma_shipment_id, by_order)
        # The same origin text alone is not the same order.
        lookalike = self._delivery([(self.ambient, 2)], pack=False)
        lookalike.origin = ordered.origin
        lookalike.sudo().move_ids.reference_ids = False
        self._pack(lookalike)
        self.assertEqual(lookalike.pharma_shipment_id, oldest)
        other_order = self._delivery([(self.ambient, 2)])
        self.assertEqual(other_order.pharma_shipment_id, oldest)

    def test_deliveries_of_one_order_are_combined_by_hand(self):
        """Create / Add to Shipment puts free deliveries of one customer on one
        shipment."""
        first = self._delivery([(self.ambient, 5)])
        later = self._delivery([(self.cold, 5)])
        shipment = self._created_shipment(first | later)
        self.assertEqual(shipment.delivery_ids.picking_id, first | later)
        self.assertEqual(self.env['pharma.shipment'].search_count(
            [('picking_ids', 'in', later.ids)]), 1)

    def test_draft_shipment_follows_its_deliveries(self):
        self._auto()
        picking = self._delivery([(self.ambient, 30)])
        shipment = self._created_shipment(picking)
        self.assertEqual(shipment.line_ids.quantity, 30)
        picking.move_line_ids.quantity = 20
        self.assertEqual(shipment.line_ids.quantity, 20)
        picking.do_unreserve()
        self.assertFalse(shipment.line_ids)
        self.assertEqual(shipment.delivery_ids.picking_id, picking, 'the delivery stays on it')
        self.assertIn('Not packed yet', shipment.ready_issues)
        picking.action_assign()
        self.assertEqual(shipment.line_ids.quantity, 30)
        self.assertFalse(picking.pharma_is_packed)
        self._pack(picking)
        self.assertTrue(shipment.delivery_ids.is_packed)
        self.assertNotIn('Not packed yet', shipment.ready_issues or '')

    def test_loaded_shipment_blocks_delivery_changes(self):
        picking = self._delivery([(self.ambient, 30)])
        shipment = self._loaded(self._created_shipment(picking))
        with self.assertRaisesRegex(UserError, 'loaded on shipment'):
            picking.move_line_ids.quantity = 10
        with self.assertRaisesRegex(UserError, 'loaded on shipment'):
            picking.move_line_ids.result_package_id = False
        with self.assertRaisesRegex(UserError, 'loaded on shipment'):
            picking.do_unreserve()
        other = self._delivery([(self.ambient, 5)])
        with self.assertRaisesRegex(UserError, 'draft shipment only'):
            shipment._add_pickings(other)
        with self.assertRaisesRegex(UserError, 'only be added or removed while it is a draft'):
            shipment.delivery_ids.unlink()
        shipment.action_reset_draft()
        picking.move_line_ids.quantity = 10
        self.assertEqual(shipment.line_ids.quantity, 10)

    def test_cancelled_delivery_leaves_its_shipment(self):
        self._auto()
        first = self._delivery([(self.ambient, 5)])
        shipment = first.pharma_shipment_id
        second = self._delivery([(self.cold, 5)])
        shipment.picking_ids = [Command.link(second.id)]
        second.action_cancel()
        self.assertEqual(shipment.delivery_ids.picking_id, first)
        first.action_cancel()
        self.assertEqual(shipment.state, 'cancel', 'an automatic shipment left empty is cancelled')
        self._auto_off()
        manual = self._created_shipment(self._delivery([(self.ambient, 2)]))
        manual.delivery_ids.picking_id.action_cancel()
        self.assertEqual(manual.state, 'draft', 'a shipment made by hand stays')

    def test_receipts_get_no_shipment(self):
        self._auto()
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.in_type_id.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.stock.id,
            'move_ids': [Command.create({
                'product_id': self.ambient.id, 'product_uom_qty': 5,
                'product_uom': self.ambient.uom_id.id,
                'location_id': self.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': self.stock.id})],
        })
        receipt.action_confirm()
        self.assertFalse(receipt.pharma_shipment_id)
        self.assertFalse(receipt.dispatch_status)
        self.assertFalse(receipt.pharma_storage_class_id)

    def test_stock_user_without_pharma_rights_packs(self):
        """Packing by a stock user without pharma rights still creates the shipment."""
        self._auto()
        stock_user = self.env['res.users'].sudo().create({
            'name': 'Stock Only', 'login': 'stock_only_dispatch',
            'group_ids': [Command.set((self.env.ref('stock.group_stock_user')
                                       | self.env.ref('stock.group_tracking_lot')).ids)]})
        picking = self._delivery([(self.ambient, 5)], pack=False)
        package = self.env['stock.package'].sudo().create({'package_type_id': self.carton_type.id})
        picking.with_user(stock_user).move_line_ids.result_package_id = package
        self.assertTrue(picking.pharma_shipment_id.auto_created)

    # ------------------------------------------------------------------
    # By hand: Create / Add to Shipment, Add Deliveries
    # ------------------------------------------------------------------
    def test_create_or_add_to_shipment_checks(self):
        mine = self._delivery([(self.ambient, 5)])
        theirs = self._delivery([(self.ambient, 5)], partner=self.other_customer)
        loose = self._delivery([(self.ambient, 5)], pack=False)
        with self.assertRaisesRegex(UserError, 'serves one customer address'):
            (mine | theirs).action_create_shipment()
        with self.assertRaisesRegex(UserError, 'is not packed'):
            loose.action_create_shipment()
        cold = self._delivery([(self.cold, 5)])
        shipment = self._created_shipment(mine | cold)
        self.assertEqual(shipment.delivery_ids.picking_id, mine | cold)
        self.assertEqual(shipment.partner_id, self.customer)
        with self.assertRaisesRegex(UserError, 'already on shipment'):
            self._created_shipment(mine | self._delivery([(self.ambient, 2)]))
        # QA reviews but does not build shipments.
        qa_only = self.env['res.users'].sudo().create({
            'name': 'QA Only', 'login': 'qa_only_dispatch',
            'group_ids': [Command.set((self.env.ref('pharmaceutical_base.group_pharma_role_qa')
                                       | self.env.ref('stock.group_stock_user')).ids)]})
        picking = self._delivery([(self.ambient, 5)])
        with self.assertRaisesRegex(AccessError, 'Only pharma Users build shipments'):
            picking.with_user(qa_only).action_create_shipment()

    def test_deliveries_selected_on_the_shipment(self):
        """The Deliveries field selects the customer's packed deliveries."""
        first = self._delivery([(self.ambient, 5)])
        second = self._delivery([(self.cold, 5)])
        shipment = self.env['pharma.shipment'].create({
            'partner_id': self.customer.id,
            'picking_ids': [Command.set((first | second).ids)]})
        self.assertEqual(shipment.delivery_ids.picking_id, first | second)
        self.assertEqual(len(shipment.line_ids), 2)
        shipment.picking_ids = [Command.unlink(second.id)]
        self.assertEqual(shipment.delivery_ids.picking_id, first)
        self.assertFalse(second.pharma_shipment_id)
        loose = self._delivery([(self.ambient, 5)], pack=False)
        with self.assertRaisesRegex(UserError, 'is not packed'):
            shipment.picking_ids = [Command.link(loose.id)]
        other = self._empty_shipment()
        with self.assertRaisesRegex(UserError, 'already on shipment'):
            other.picking_ids = [Command.link(first.id)]
        with self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['pharma.shipment'].create({}).flush_recordset()  # address is required
        self._loaded(shipment)
        with self.assertRaisesRegex(UserError, 'draft shipment only'):
            shipment.picking_ids = [Command.link(second.id)]
        with self.assertRaisesRegex(UserError, 'only be added or removed while it is a draft'):
            shipment.picking_ids = [Command.unlink(first.id)]

    def test_delivery_named_by_its_order_number(self):
        """A delivery is shown and found by its delivery order number (there
        is no separate delivery code)."""
        self.assertNotIn('pharma_delivery_code', self.env['stock.picking']._fields)
        picking = self._delivery([(self.ambient, 5)])
        shipment = self._created_shipment(picking)
        self.assertTrue(shipment.delivery_ids.display_name.startswith(picking.name))
        self.assertEqual(self.env['pharma.shipment'].search(
            [('picking_ids.name', 'ilike', picking.name)]), shipment)

    def test_add_deliveries_lists_the_customer_deliveries_ticked(self):
        self._auto()
        second = self._delivery([(self.cold, 5)])  # alone on its own shipment
        self.assertTrue(second.pharma_shipment_id.auto_created)
        self._auto_off()
        first = self._delivery([(self.ambient, 5)])
        shipment = self._shipment_from(first)
        third = self._delivery([(self.ambient, 5)])  # no shipment
        self._delivery([(self.ambient, 5)], partner=self.other_customer)
        self._delivery([(self.ambient, 5)], pack=False)
        action = shipment.action_add_deliveries()
        wizard = self.env[action['res_model']].browse(action['res_id'])
        self.assertEqual(wizard.line_ids.picking_id, second | third)
        self.assertTrue(all(wizard.line_ids.mapped('add')))
        wizard.line_ids.filtered(lambda line: line.picking_id == third).add = False
        wizard.action_add()
        self.assertEqual(shipment.delivery_ids.picking_id, first | second)
        self.assertEqual(third.dispatch_status, 'not_assigned')

    def test_one_line_per_delivery_with_packages_and_logger(self):
        picking = self._delivery([(self.cold, 150)])  # two batches, one cold box
        shipment = self._created_shipment(picking)
        delivery = shipment.delivery_ids
        self.assertEqual(len(delivery), 1)
        self.assertEqual(len(shipment.line_ids), 2)
        self.assertEqual(delivery.package_count, 1)
        self.assertEqual(delivery.cold_box_ids, delivery.package_ids)
        self.assertEqual(shipment.cold_box_ids, delivery.package_ids)
        self.assertEqual(delivery.range_display, '2–8 °C')
        delivery.logger_ids = self.logger
        self.assertEqual(shipment.logger_ids, self.logger)
        ambient = self._delivery([(self.ambient, 5)])
        shipment._add_pickings(ambient)
        ambient_delivery = shipment.delivery_ids.filtered(lambda d: d.picking_id == ambient)
        with self.assertRaisesRegex(ValidationError, 'without a temperature logger'):
            ambient_delivery.logger_ids = self.logger_2
        cold_2 = self._delivery([(self.cold, 5)])
        shipment._add_pickings(cold_2)
        with self.assertRaisesRegex(ValidationError, 'cannot monitor two deliveries'):
            shipment.delivery_ids.filtered(lambda d: d.picking_id == cold_2).logger_ids = self.logger

    # ------------------------------------------------------------------
    # Split
    # ------------------------------------------------------------------
    def test_unpacked_deliveries_move_to_new_shipment(self):
        packed = self._delivery([(self.ambient, 5)])
        late = self._delivery([(self.cold, 5)])
        shipment = self._created_shipment(packed | late)
        late.move_line_ids.result_package_id = False  # unpacked again at the dock
        self.assertIn('Not packed yet: %s' % late.name, shipment.ready_issues)
        action = shipment.action_open_split()
        wizard = self.env['pharma.shipment.split'].browse(action['res_id'])
        self.assertEqual(wizard.line_ids.filtered('move').picking_id, late,
                         'deliveries not packed are ticked')
        new = self.env['pharma.shipment'].browse(wizard.action_split()['res_id'])
        self.assertEqual(new.delivery_ids.picking_id, late)
        self.assertEqual(new.line_ids.picking_id, late)
        self.assertEqual(new.split_from_id, shipment)
        self.assertEqual(new.partner_id, shipment.partner_id)
        self.assertEqual(shipment.split_count, 1)
        self.assertEqual(shipment.delivery_ids.picking_id, packed)
        self.assertEqual(late.pharma_shipment_id, new)
        self._loaded(shipment)
        self.assertEqual(shipment.state, 'ready')

    def test_split_guards(self):
        shipment = self._created_shipment()
        with self.assertRaisesRegex(UserError, 'single delivery'):
            shipment.action_open_split()
        shipment._add_pickings(self._delivery([(self.ambient, 5)]))
        with self.assertRaisesRegex(UserError, 'moving everything'):
            self._split(shipment, shipment.delivery_ids.picking_id)
        with self.assertRaisesRegex(UserError, 'Tick the deliveries'):
            self._split(shipment, self.env['stock.picking'])

    def test_split_cold_chain(self):
        ambient = self._delivery([(self.ambient, 5)])
        cold = self._delivery([(self.cold, 5)])
        shipment = self._created_shipment(ambient | cold)
        self.assertTrue(shipment.can_split_cold_chain)
        self.assertTrue(shipment.temperature_controlled)
        new = self.env['pharma.shipment'].browse(shipment.action_split_cold_chain()['res_id'])
        self.assertEqual(new.delivery_ids.picking_id, cold)
        self.assertTrue(new.temperature_controlled)
        self.assertFalse(shipment.temperature_controlled)
        self.assertFalse(shipment.can_split_cold_chain)
        with self.assertRaises(UserError):
            shipment.action_split_cold_chain()

    def test_ready_shipment_split_then_dispatch_both(self):
        ambient = self._delivery([(self.ambient, 5)])
        second = self._delivery([(self.ambient, 7)])
        shipment = self._loaded(self._created_shipment(ambient | second))
        new = self._split(shipment, second)
        self.assertEqual(shipment.state, 'ready')
        self._dispatched(new, driver_ids=[Command.set(self.driver_3.ids)])
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')

    def test_form_shows_order_lines_when_deliveries_are_selected(self):
        """Selecting deliveries lists their order lines at once, before saving;
        the first delivery gives the address and the shipment saves."""
        first = self._delivery([(self.ambient, 5)])
        second = self._delivery([(self.cold, 3), (self.cool, 2)])
        form = Form(self.env['pharma.shipment'])
        form.picking_ids.add(first)
        self.assertEqual(form.partner_id, self.customer)
        self.assertEqual(len(form.order_line_ids), 1)
        form.picking_ids.add(second)
        self.assertEqual(len(form.order_line_ids), 3)
        shipment = form.save()
        self.assertEqual(shipment.partner_id, self.customer)
        self.assertEqual(shipment.delivery_ids.picking_id, first | second)
        self.assertEqual(shipment.order_line_ids.product_id, self.ambient | self.cold | self.cool)
        self.assertEqual(len(shipment.line_ids), 3)
        found = self.env['stock.picking'].name_search(second.name)
        self.assertEqual(found[0][0], second.id)
        # Only the customer's selectable deliveries are offered.
        theirs = self._delivery([(self.ambient, 2)], partner=self.other_customer)
        offered = self.env['stock.picking'].search([
            ('picking_type_code', '=', 'outgoing'), ('partner_id', '=', shipment.partner_id.id),
            ('pharma_selectable', '=', True)])
        self.assertNotIn(theirs, offered)
        self.assertNotIn(first, offered, 'already on this shipment by hand')

    def test_address_comes_from_the_deliveries(self):
        """The delivery address is computed from the deliveries; only packed
        deliveries are offered, and a shipment needs deliveries to get one."""
        with self.assertRaisesRegex(ValidationError, 'delivery address'):
            self.env['pharma.shipment'].create({})
        loose = self._delivery([(self.ambient, 5)], pack=False)
        packed = self._delivery([(self.ambient, 5)], partner=self.other_customer)
        offered = self.env['stock.picking'].search([
            ('picking_type_code', '=', 'outgoing'), ('pharma_selectable', '=', True)])
        self.assertNotIn(loose, offered, 'not packed: not offered')
        self.assertIn(packed, offered)
        shipment = self.env['pharma.shipment'].create(
            {'picking_ids': [Command.set(packed.ids)]})
        self.assertEqual(shipment.partner_id, self.other_customer)
        # The address stays when the last delivery leaves the shipment.
        shipment.picking_ids = [Command.clear()]
        self.assertEqual(shipment.partner_id, self.other_customer)

    def test_unreleased_delivery_still_gets_its_shipment(self):
        """A delivery packed while its batch waits for QA release still gets its
        shipment, which then shows why it cannot be marked ready."""
        self._auto()
        picking = self._delivery([(self.cold, 5)], pack=False)
        picking.move_line_ids.lot_id.sudo().lot_status = 'quarantine'  # QA puts it back
        self._pack(picking)
        self.assertIn('Batches not QA-released', picking.pharma_shipment_id.ready_issues)

    def test_customer_deliveries_can_go_on_separate_shipments(self):
        """Two deliveries of one customer can travel on different shipments."""
        first = self._delivery([(self.ambient, 5)])
        second = self._delivery([(self.cold, 5)])
        shipment_a = self._empty_shipment()
        shipment_a.picking_ids = [Command.link(first.id)]
        self.assertFalse(second.pharma_shipment_id, 'the other delivery stays free')
        second.move_line_ids.quantity = 4
        self.assertFalse(second.pharma_shipment_id)
        shipment_b = self._empty_shipment()
        shipment_b.picking_ids = [Command.link(second.id)]
        self.assertEqual(first.pharma_shipment_id, shipment_a)
        self.assertEqual(second.pharma_shipment_id, shipment_b)

