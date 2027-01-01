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
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestLivestockStock(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        viewer = cls.env.ref('agriculture_basic.group_agri_viewer')
        for feature in ('livestock', 'animal', 'equipment'):
            viewer.implied_ids += cls.env.ref(f'agriculture_basic.group_feature_{feature}')
        for xmlid in ('agriculture_basic.group_agri_manager', 'purchase.group_purchase_manager',
                      'stock.group_stock_manager'):
            cls.env.user.group_ids += cls.env.ref(xmlid)
        cls.eggs, cls.feed, cls.goat = cls.env['product.product'].create([
            {'name': 'Eggs', 'is_storable': True, 'agri_type': 'produce', 'standard_price': 2},
            {'name': 'Feed', 'is_storable': True, 'agri_type': 'feed', 'standard_price': 10},
            {'name': 'Goat', 'is_storable': True, 'agri_type': 'livestock', 'purchase_method': 'receive'}])
        cls.worker = new_test_user(cls.env, 'stock_worker', 'agriculture_basic.group_agri_user')
        cls.farm = cls.env['agriculture.farm'].create({'name': 'Hen Farm', 'user_ids': [(4, cls.worker.id)]})
        cls.stock = cls.farm.warehouse_id.lot_stock_id
        cls.flock = cls.env['agriculture.flock'].create(
            {'farm_id': cls.farm.id, 'species': 'goat', 'initial_count': 10})
        cls.flock.action_start()

    def _on_hand(self, product):
        self.env.invalidate_all()
        return product.with_context(location=self.stock.id).qty_available

    def _production(self, **vals):
        return self.env['agriculture.flock.production'].with_user(self.worker).create(
            {'flock_id': self.flock.id, 'product_id': self.eggs.id, 'quantity': 30, **vals})

    def test_production(self):
        record = self._production()
        self.assertEqual((record.state, self._on_hand(self.eggs), self.flock.produced_qty), ('draft', 0, 0))
        record.quantity = 40
        with self.assertRaises(UserError):
            self.flock.action_close()
        record.action_done()
        record.action_done()
        self.assertEqual((record.state, self._on_hand(self.eggs), self.flock.produced_qty), ('done', 40, 40))
        self.assertEqual(self.flock.total_cost, 0, "Produce is not a cost")
        for change in (lambda: record.write({'quantity': 1}), lambda: record.with_user(self.env.user).unlink(),
                       record.action_draft):
            with self.assertRaises(UserError):
                change()
        record.with_user(self.env.user).action_draft()
        self.assertEqual((record.state, self._on_hand(self.eggs), self.flock.produced_qty), ('draft', 0, 0))
        record.action_done()
        self.env['stock.quant']._update_available_quantity(self.eggs, self.stock, -15)
        with self.assertRaisesRegex(UserError, "Only 25"):
            record.with_user(self.env.user).action_draft()
        self.flock.action_close()
        with self.assertRaises(UserError):
            record.with_user(self.env.user).action_draft()

    def test_production_without_product_and_by_lot(self):
        note = self._production(product_id=False, quantity=5)
        note.action_done()
        self.assertEqual((note.state, self.flock.produced_qty), ('done', 5))
        self.assertFalse(note.move_id)
        self.eggs.tracking = 'lot'
        records = self._production() + self._production()
        records.action_done()
        self.assertEqual(len(records.lot_id), 2)
        self.assertEqual(self._on_hand(self.eggs), 60)
        records[0].with_user(self.env.user).action_draft()
        self.assertEqual(self._on_hand(self.eggs), 30)

    def test_feed(self):
        self.env['stock.quant']._update_available_quantity(self.feed, self.stock, 50)
        record = self.env['agriculture.flock.input'].with_user(self.worker).create(
            {'flock_id': self.flock.id, 'product_id': self.feed.id, 'qty': 3})
        self.assertEqual((record.state, self._on_hand(self.feed), self.flock.total_cost), ('draft', 50, 0))
        record.qty = 4
        record.action_done()
        self.assertEqual((record.state, record.cost, self._on_hand(self.feed), self.flock.total_cost),
                         ('done', 40, 46, 40))
        for change in (lambda: record.write({'qty': 1}), lambda: record.with_user(self.env.user).unlink()):
            with self.assertRaises(UserError):
                change()
        record.with_user(self.env.user).action_draft()
        self.assertEqual((record.cost, self._on_hand(self.feed), self.flock.total_cost), (0, 50, 0))
        record.with_user(self.env.user).action_done()
        self.assertEqual((record.cost, self._on_hand(self.feed), self.flock.total_cost), (40, 46, 40))
        # a product that is not kept in stock is charged at its cost
        vet = self.env['product.product'].create({'name': 'Vaccine', 'agri_type': 'medicine', 'standard_price': 7})
        dose = record.create({'flock_id': self.flock.id, 'product_id': vet.id, 'qty': 1})
        dose.action_done()
        self.env.invalidate_all()
        self.assertEqual(self.flock.total_cost, 47)
        dose.with_user(self.env.user).action_draft()
        self.env.invalidate_all()
        self.assertEqual(self.flock.total_cost, 40)
        dose.with_user(self.env.user).unlink()

    def test_feed_log_status(self):
        """Only the manager's Set to Draft reopens a confirmed feed log."""
        self.env['stock.quant']._update_available_quantity(self.feed, self.stock, 100)
        log = self.env['agriculture.flock.input'].with_user(self.worker).create(
            {'flock_id': self.flock.id, 'product_id': self.feed.id, 'qty': 10})
        log.action_done()
        for change in (lambda: log.write({'state': 'draft'}), log.action_draft):
            with self.assertRaises(UserError):
                change()
        self.assertEqual((log.state, self._on_hand(self.feed), log.copy().state), ('done', 90, 'draft'))
        log.with_user(self.env.user).action_draft()
        self.assertEqual((log.state, self._on_hand(self.feed)), ('draft', 100))

    def test_only_a_manager_reverses_a_death(self):
        animal = self.env['agriculture.animal'].with_user(self.worker).create(
            {'ear_tag': 'DEAD-1', 'farm_id': self.farm.id, 'flock_id': self.flock.id, 'species': 'goat'})
        animal.action_mark_dead()
        with self.assertRaises(UserError):
            animal.action_set_active()
        self.assertEqual((animal.state, len(self.flock.mortality_ids)), ('dead', 1))
        animal.with_user(self.env.user).action_set_active()
        self.assertEqual((animal.state, len(self.flock.mortality_ids)), ('active', 0))

    # ------------------------------------------------------------------ purchase
    def _purchase(self, flock=None, qty=3):
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id, 'picking_type_id': self.farm.warehouse_id.in_type_id.id,
            'order_line': [Command.create({'product_id': self.goat.id, 'product_qty': qty, 'price_unit': 50,
                                           'agri_flock_id': flock and flock.id})]})
        order.button_confirm()
        self.assertFalse(order.agri_can_create_animals, "The animals have not arrived")
        order.picking_ids.move_ids.write({'quantity': qty, 'picked': True})
        order.picking_ids._action_done()
        return order

    def _wizard(self, order):
        action = order.action_agri_create_animals()
        return Form(self.env[action['res_model']].with_context(**action['context']))

    def test_purchase_without_batch(self):
        order = self._purchase()
        self.assertTrue(order.agri_can_create_animals)
        form = self._wizard(order)
        self.assertEqual((form.farm_id, form.quantity, len(form.line_ids)), (self.farm, 3, 3))
        form.species = 'goat'
        form.quantity = 2
        self.assertEqual(len(form.line_ids), 2)
        with form.line_ids.edit(0) as line:
            line.ear_tag = 'IN-77'
            line.sex = 'female'
        form.save().action_create_animals()
        animals = order.order_line.agri_animal_ids
        self.assertEqual(set(animals.mapped('ear_tag')), {'IN-77', f'{order.name}-002'})
        self.assertEqual((animals.farm_id, animals.purchase_order_id), (self.farm, order))
        self.assertFalse(animals.flock_id)
        self.assertEqual(self.flock.current_count, 10)
        form = self._wizard(order)
        self.assertEqual((form.quantity, form.first_number), (1, 3))
        form.species = 'goat'
        action = form.save().action_create_animals()
        self.assertEqual(self.env['agriculture.animal'].browse(action['res_id']).ear_tag, f'{order.name}-003')
        self.assertEqual((order.agri_can_create_animals, order.agri_animal_count), (False, 3))
        with self.assertRaises(UserError):
            order.action_agri_create_animals()

    def test_purchase_with_batch(self):
        order = self._purchase(self.flock)
        self.env.invalidate_all()
        self.assertEqual(self.flock.current_count, 13)
        self._wizard(order).save().action_create_animals()
        self.env.invalidate_all()
        self.assertEqual(len(self.flock.animal_ids), 3)
        self.assertEqual(self.flock.animal_ids.mapped('species'), ['goat'] * 3)
        self.assertEqual(self.flock.current_count, 13, "Registering the animals does not count them twice")

    # ------------------------------------------------------------------ equipment
    def test_machine_under_repair_is_not_offered(self):
        self.env['maintenance.team'].sudo().create({'name': 'Shop', 'company_id': self.env.company.id})
        good, broken = self.env['maintenance.equipment'].create([
            {'name': name, 'agri_equipment': True} for name in ('Good', 'Broken')])
        request = self.env['maintenance.request'].create({'name': 'Leak', 'equipment_id': broken.id})
        both = [('id', 'in', (good + broken).ids)]
        Equipment = self.env['maintenance.equipment'].with_user(self.worker)
        self.assertEqual(Equipment.search(both + [('agri_status', '=', 'available')]), good)
        self.assertEqual(Equipment.search(both + [('agri_status', '!=', 'available')]), broken)
        self.assertEqual(Equipment.search(both + [('agri_status', 'in', ('available', 'repair'))]), good + broken)
        self.assertIn("('agri_status', '=', 'available')", self.env['agriculture.equipment.usage']._fields['equipment_id'].domain)
        request.stage_id = self.env.ref('maintenance.stage_3')
        self.assertEqual(Equipment.search(both + [('agri_status', '=', 'available')]), good + broken)
