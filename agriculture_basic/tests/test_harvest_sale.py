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
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .test_crop_finance import CropFinanceCommon


@tagged('post_install', '-at_install')
class TestHarvestSale(CropFinanceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref('agriculture_basic.group_agri_viewer').implied_ids += cls.env.ref(
            'agriculture_basic.group_feature_sale')
        for xmlid in ('sales_team.group_sale_manager', 'stock.group_stock_manager'):
            cls.env.user.group_ids += cls.env.ref(xmlid)
        cls.wheat = cls.produce.product_variant_id
        cls.wheat.write({'tracking': 'lot', 'invoice_policy': 'order', 'taxes_id': [Command.clear()]})
        cls.grade_a, cls.grade_b, cls.reject = cls.env['agriculture.grade'].create([
            {'name': 'Top', 'code': 'TOP'}, {'name': 'Second', 'code': 'SEC'},
            {'name': 'Bad', 'code': 'BAD', 'is_waste': True}])
        cls.cycle.action_start_growing()
        cls.harvest = cls._harvest(cls.cycle, (cls.grade_a, 80), (cls.grade_b, 20), (cls.reject, 5))
        cls.harvest.action_done()

    @classmethod
    def _harvest(cls, cycle, *lines):
        return cls.env['agriculture.harvest'].create({
            'cycle_id': cycle.id,
            'line_ids': [Command.create({'grade_id': grade.id, 'qty': qty}) for grade, qty in lines]})

    def _order(self, harvest=None, user=None):
        """What the button does, up to the customer."""
        harvest = (harvest or self.harvest).with_user(user or self.env.user)
        action = harvest.action_create_sale_order()
        form = Form(self.env['sale.order'].with_user(user or self.env.user).with_context(**action['context']))
        form.partner_id = self.partner_a
        return form.save()

    def test_order_delivery_and_revenue(self):
        self.assertTrue(self.harvest.can_sell)
        self.assertEqual(self.harvest.left_qty, 100)
        order = self._order()
        self.assertEqual(order.origin, self.harvest.name)
        self.assertEqual(order.order_line.mapped('product_uom_qty'), [80, 20], "One line per grade, no rejects")
        self.assertEqual(order.order_line.mapped('price_unit'), [30, 30])
        self.assertEqual(order.order_line.agri_harvest_line_id.grade_id, self.grade_a + self.grade_b)
        self.assertEqual((self.harvest.left_qty, self.harvest.can_sell, self.harvest.sale_order_count), (0, False, 1))
        with self.assertRaises(UserError):
            self.harvest.action_create_sale_order()
        order.action_confirm()
        self.assertEqual(order.warehouse_id, self.farm.warehouse_id)
        order.picking_ids.move_ids.write({'picked': True})
        order.picking_ids._action_done()
        self.assertEqual(self.wheat.with_context(location=self.farm.warehouse_id.lot_stock_id.id).qty_available, 0)
        self.assertEqual(self.cycle.revenue, 0, "Revenue comes with the invoice")
        order._create_invoices().action_post()
        self._refresh()
        self.assertEqual((self.cycle.revenue, self.cycle.total_cost, self.cycle.profit), (3000, 0, 3000))
        self.assertEqual(self.cycle.sale_order_count, 1)
        self.assertEqual(self.env['sale.order'].search(self.cycle.action_view_sales()['domain']), order)
        self.assertEqual(self.env['sale.order'].search(self.harvest.action_view_sales()['domain']), order)
        invoice = order.invoice_ids
        invoice._reverse_moves(cancel=True)
        self._refresh()
        self.assertEqual(self.cycle.revenue, 0, "A credit note takes it back")

    def test_the_lot_of_the_harvest_is_delivered(self):
        later = self._harvest(self.cycle, (self.grade_a, 10))
        later.action_done()
        order = self._order(later)
        order.action_confirm()
        order.picking_ids.action_assign()
        self.assertTrue(later.line_ids.lot_id)
        self.assertEqual(order.picking_ids.move_line_ids.lot_id, later.line_ids.lot_id)
        self.assertEqual(sum(order.picking_ids.move_line_ids.mapped('quantity')), 10)
        copy = order.copy()
        self.assertEqual(copy.order_line.agri_harvest_line_id, later.line_ids)
        with self.assertRaises(ValidationError):
            copy.action_confirm()

    def test_part_sales_and_overselling(self):
        first = self._order()
        first.order_line[0].product_uom_qty = 50
        first.order_line[1].unlink()
        self.assertEqual(self.harvest.left_qty, 50)
        second = self._order()
        self.assertEqual(second.order_line.mapped('product_uom_qty'), [30, 20])
        first.action_confirm()
        second.order_line[0].product_uom_qty = 31
        with self.assertRaisesRegex(ValidationError, "Only 30"):
            second.action_confirm()
        second.order_line[0].product_uom_qty = 30
        second.action_confirm()
        with self.assertRaises(ValidationError):
            first.order_line.product_uom_qty = 51
        second._action_cancel()
        self.assertEqual(self.harvest.left_qty, 50, "A cancelled order gives it back")

    def test_wrong_product_grade_and_state(self):
        order = self._order()
        with self.assertRaises(ValidationError):
            order.order_line[0].product_id = self.seed.product_variant_id
        with self.assertRaises(ValidationError):
            order.order_line[0].agri_harvest_line_id = self.harvest.line_ids[2]
        draft = self._harvest(self.cycle, (self.grade_a, 10))
        self.assertFalse(draft.can_sell)
        with self.assertRaises(ValidationError):
            order.order_line[0].agri_harvest_line_id = draft.line_ids

    def test_one_farm_per_order(self):
        farm = self.env['agriculture.farm'].create({'name': 'Far Farm'})
        cycle = self.env['agriculture.crop.cycle'].create({
            'farm_id': farm.id, 'crop_id': self.crop.id, 'area': 1,
            'plot_id': self.env['agriculture.plot'].create({'name': 'F', 'farm_id': farm.id, 'area': 1}).id,
            'date_sowing_planned': '2026-11-01', 'date_harvest_planned': '2027-03-01'})
        cycle.action_confirm()
        cycle.action_start_growing()
        other = self._harvest(cycle, (self.grade_a, 10))
        other.action_done()
        order = self._order()
        order.order_line = [Command.create({
            'product_id': self.wheat.id, 'product_uom_qty': 10, 'agri_harvest_line_id': other.line_ids.id})]
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_who_sees_the_button(self):
        farm_user = new_test_user(self.env, 'sale_farm', 'agriculture_basic.group_agri_user')
        seller = new_test_user(
            self.env, 'sale_both', 'agriculture_basic.group_agri_viewer,sales_team.group_sale_salesman')
        sales_only = new_test_user(self.env, 'sale_only', 'sales_team.group_sale_salesman_all_leads')
        self.farm.user_ids += farm_user + seller
        self.assertFalse(self.harvest.with_user(farm_user).can_sell)
        self.assertEqual(self.harvest.with_user(farm_user).left_qty, 100)
        self.assertTrue(self.harvest.with_user(seller).can_sell)
        order = self._order(user=seller)
        self.assertEqual(order.user_id, seller)
        # a colleague without agriculture rights can finish the sale
        self.env.invalidate_all()
        order = order.with_user(sales_only)
        Form(order)
        order.action_confirm()
        order._create_invoices()
        self.assertEqual(order.invoice_ids.invoice_line_ids.mapped('analytic_distribution'),
                         [{str(self.cycle.analytic_account_id.id): 100.0}] * 2)
