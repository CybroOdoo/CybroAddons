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
class TestWorkCost(CropFinanceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        viewer = cls.env.ref('agriculture_basic.group_agri_viewer')
        for feature in ('equipment', 'labour', 'sale'):
            viewer.implied_ids += cls.env.ref(f'agriculture_basic.group_feature_{feature}')
        cls.ali, cls.sara = cls.env['hr.employee'].sudo().create([
            {'name': name, 'agri_is_worker': True, 'agri_worker_type': 'casual', 'hourly_cost': cost,
             'company_id': cls.env.company.id} for name, cost in (('Ali', 10), ('Sara', 20))])
        cls.tractor, cls.pump = cls.env['maintenance.equipment'].create([
            {'name': name, 'agri_equipment': True, 'agri_hourly_rate': 100} for name in ('Tractor', 'Pump')])
        cls.worker = new_test_user(cls.env, 'cost_worker', 'agriculture_basic.group_agri_user')
        cls.farm.user_ids += cls.worker

    def _hours(self, employee, machine):
        return {
            'timesheet_ids': [Command.create({'employee_id': employee.id, 'unit_amount': 3})] if employee else [],
            'equipment_usage_ids': [Command.create({'equipment_id': machine.id, 'hours': 2})] if machine else []}

    def _activity(self, name, employee=None, machine=None, cycle=None):
        return self.env['agriculture.field.activity'].create({
            'name': name, 'cycle_id': (cycle or self.cycle).id,
            'type_id': self.env.ref('agriculture_basic.activity_type_land_prep').id, **self._hours(employee, machine)})

    def _analytic_cost(self):
        """Total of the analytic lines, none of which has a journal entry."""
        lines = self.env['account.analytic.line'].search([
            ('auto_account_id', 'in', self.cycle.analytic_account_id.ids)])
        self.assertFalse(lines.move_line_id)
        return -sum(lines.mapped('amount'))

    def test_one_job_at_a_time(self):
        first = self._activity('Plough', self.ali, self.tractor)
        same_worker = self._activity('Weed', self.ali, None, self.other_cycle)
        same_machine = self._activity('Level', None, self.tractor)
        free = self._activity('Spray', self.sara, self.pump)
        empty = self._activity('Walk')
        first.with_user(self.worker).action_start()
        with self.assertRaisesRegex(ValidationError, "Ali is still busy on Plough"):
            same_worker.with_user(self.worker).action_start()
        with self.assertRaisesRegex(ValidationError, "Tractor is still busy on Plough"):
            same_machine.action_start()
        (free + empty).action_start()
        with self.assertRaises(ValidationError):
            empty.write(self._hours(self.ali, None))
        first.action_done()
        same_worker.action_start()
        with self.assertRaises(ValidationError):
            first.action_reopen()

    def test_two_started_together(self):
        both = self._activity('A', self.ali) + self._activity('B', self.ali)
        with self.assertRaises(ValidationError):
            both.action_start()

    def test_activity_cost(self):
        budget = self._budget(labour=100, equipment=100)
        activity = self._activity('Plough', self.ali, self.tractor).with_user(self.worker)
        activity.action_start()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 0)
        activity.action_done()
        self._refresh()
        self.assertEqual((self.cycle.total_cost, budget.actual_cost, self._analytic_cost()), (230, 230, 230))
        actual = {line.category: line.actual for line in budget.line_ids}
        self.assertEqual((actual['labour'], actual['equipment']), (30, 200))
        self.assertEqual(activity.timesheet_hours, 3)
        self.assertEqual(self.cycle.timesheet_hours, 3)
        # hours written down, changed and deleted after the work
        activity.write(self._hours(self.sara, self.pump))
        self._refresh()
        self.assertEqual((self.cycle.total_cost, self._analytic_cost()), (490, 490))
        activity.timesheet_ids.filtered(lambda t: t.employee_id.id == self.ali.id).unit_amount = 4
        activity.equipment_usage_ids[0].hours = 1
        self._refresh()
        self.assertEqual((self.cycle.total_cost, self._analytic_cost()), (400, 400))
        activity.timesheet_ids.unlink()
        activity.equipment_usage_ids[0].unlink()
        self._refresh()
        left = self.cycle.total_cost
        self.assertIn(left, (100, 200))
        self.assertEqual(self._analytic_cost(), left)
        activity.with_user(self.env.user).action_reopen()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 0)
        self.assertFalse(activity.equipment_usage_ids.sudo().work_cost_line_id)
        activity.action_done()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, left)

    def test_harvest_cost(self):
        budget = self._budget(labour=100, equipment=100)
        self.cycle.action_start_growing()
        harvest = self.env['agriculture.harvest'].with_user(self.worker).create({
            'cycle_id': self.cycle.id, **self._hours(self.ali, self.tractor),
            'line_ids': [Command.create({'grade_id': self.env['agriculture.grade'].search([], limit=1).id, 'qty': 10})]})
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 0)
        harvest.action_done()
        self._refresh()
        self.assertEqual((self.cycle.total_cost, budget.actual_cost, self._analytic_cost()), (230, 230, 230))

    def test_closed_cycle(self):
        activity = self._activity('Plough')
        activity.action_cancel()
        self.cycle.action_start_growing()
        self.cycle.action_close()
        with self.assertRaises(ValidationError):
            activity.action_reset()
        with self.assertRaises(ValidationError):
            self._activity('Another')

    def test_harvest_variant(self):
        attribute = self.env['product.attribute'].create({'name': 'Kind', 'value_ids': [
            Command.create({'name': name}) for name in ('Red', 'White')]})
        self.cycle.action_start_growing()
        grade = self.env['agriculture.grade'].search([('is_waste', '=', False)], limit=1)
        values = {'cycle_id': self.cycle.id, 'line_ids': [Command.create({'grade_id': grade.id, 'qty': 10})]}
        single = self.env['agriculture.harvest'].create(values)
        self.assertEqual(single.product_id, self.produce.product_variant_id)
        single.action_cancel()
        crop = self.env['product.template'].create({
            'name': 'Rice', 'agri_type': 'produce', 'is_storable': True, 'attribute_line_ids': [Command.create({
                'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})]})
        self.crop.product_tmpl_id = crop
        red, white = crop.product_variant_ids
        harvest = self.env['agriculture.harvest'].create(values)
        self.assertFalse(harvest.product_id)
        with self.assertRaisesRegex(UserError, "variant"):
            harvest.action_done()
        with self.assertRaises(ValidationError):
            harvest.product_id = self.produce.product_variant_id
        with Form(harvest.with_user(self.worker)) as form:
            form.product_id = white
        harvest.with_user(self.worker).action_done()
        stock = self.farm.warehouse_id.lot_stock_id.id
        self.assertEqual((white + red).with_context(location=stock).mapped('qty_available'), [10, 0])
        with self.assertRaises(UserError):
            harvest.product_id = red
        self.crop.product_tmpl_id = self.produce
        self.assertEqual(harvest.product_id, white, "A completed harvest keeps its produce")
        lines = harvest.action_create_sale_order()['context']['default_order_line']
        self.assertEqual(lines[0][2]['product_id'], white.id)
