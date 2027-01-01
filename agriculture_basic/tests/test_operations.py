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
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .test_crop_finance import CropFinanceCommon


@tagged('post_install', '-at_install')
class TestOperations(CropFinanceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        for feature in ('irrigation', 'health', 'labour'):
            cls.env.ref('agriculture_basic.group_agri_viewer').implied_ids += cls.env.ref(
                f'agriculture_basic.group_feature_{feature}')
        cls.wheat_seed, cls.urea = cls.env['product.product'].create([
            {'name': 'Seed HD-2967', 'agri_type': 'seed', 'is_storable': True, 'standard_price': 4,
             'agri_crop_id': cls.crop.id, 'agri_seed_rate': 40},
            {'name': 'Urea', 'agri_type': 'fertilizer', 'type': 'service', 'standard_price': 6},
        ])
        cls.stock = cls.farm.warehouse_id.lot_stock_id
        cls.env['stock.quant']._update_available_quantity(cls.wheat_seed, cls.stock, 500)
        cls.worker = new_test_user(cls.env, 'field_worker', 'agriculture_basic.group_agri_user')
        cls.farm.user_ids += cls.worker
        cls.employee = cls.env['hr.employee'].sudo().create(
            {'name': 'Farm Hand', 'agri_is_worker': True, 'agri_worker_type': 'casual', 'hourly_cost': 10})

    def _activity(self, kind='sowing', products=(), cycle=None, **vals):
        return self.env['agriculture.field.activity'].create({
            'name': kind, 'cycle_id': (cycle or self.cycle).id,
            'type_id': self.env.ref(f'agriculture_basic.activity_type_{kind}').id,
            'input_ids': [Command.create({'product_id': product.id, 'quantity': quantity})
                          for product, quantity in products],
            **vals,
        })

    def _on_hand(self, product):
        self.env.invalidate_all()
        return product.with_context(location=self.stock.id).qty_available

    # ------------------------------------------------------------------ field activities
    def test_activity_uses_products_and_charges_the_cycle(self):
        activity = self._activity(products=[(self.wheat_seed, 200), (self.urea, 10)])
        self.assertEqual(activity.input_cost, 860)
        activity.with_user(self.worker).action_done()
        self._refresh()
        self.assertEqual((activity.state, activity.date_done, activity.input_cost), ('done', self.today, 860))
        self.assertEqual(self._on_hand(self.wheat_seed), 300)
        self.assertEqual((self.cycle.state, self.cycle.total_cost), ('growing', 860))
        lines = self.env['account.analytic.line'].search([('agri_activity_id', '=', activity.id)])
        self.assertEqual(lines.mapped('agri_category'), ['input', 'input'])
        self.wheat_seed.standard_price = 99
        self.assertEqual(activity.input_cost, 860, "What was charged stays")
        for change in (lambda: activity.write({'cycle_id': self.other_cycle.id}),
                       lambda: activity.write({'input_ids': [Command.clear()]}),
                       lambda: activity.input_ids[0].write({'quantity': 1}),
                       activity.unlink, activity.action_cancel):
            with self.assertRaises(UserError):
                change()
        activity.notes = 'Good weather'
        activity.message_post(body='Note')
        activity.action_done()
        self.assertEqual(self._on_hand(self.wheat_seed), 300, "Done only once")

    def test_reopen_gives_everything_back(self):
        activity = self._activity(products=[(self.wheat_seed, 200), (self.urea, 10)])
        activity.action_done()
        with self.assertRaises(UserError):
            activity.with_user(self.worker).action_reopen()
        activity.action_reopen()
        self._refresh()
        self.assertEqual((activity.state, activity.date_done), ('in_progress', False))
        self.assertEqual((self._on_hand(self.wheat_seed), self.cycle.total_cost), (500, 0))
        activity.input_ids[0].quantity = 100
        activity.action_done()
        self._refresh()
        self.assertEqual((self._on_hand(self.wheat_seed), self.cycle.total_cost), (400, 460))

    def test_activity_needs_a_running_cycle(self):
        draft = self.cycle.copy({'plot_id': self.env['agriculture.plot'].create(
            {'name': 'P3', 'farm_id': self.farm.id, 'area': 5}).id})
        activity = self._activity('weeding', cycle=draft)
        with self.assertRaises(UserError):
            activity.action_done()
        draft.action_cancel()
        self.assertEqual(activity.state, 'cancelled')
        with self.assertRaises(ValidationError):
            self._activity(products=[(self.urea, 0)])

    def test_open_activity_keeps_the_cycle_open(self):
        activity = self._activity('weeding', date_planned=self.today - timedelta(days=1))
        self.assertTrue(activity.is_late)
        self.cycle.action_start_growing()
        with self.assertRaises(UserError):
            self.cycle.action_close()
        activity.action_start()
        activity.action_done()
        self.assertFalse(activity.is_late)
        self.cycle.action_close()
        self.assertEqual(self.cycle.state, 'closed')

    def test_farm_user_only_sees_assigned_farms(self):
        other_farm = self.env['agriculture.farm'].create({'name': 'Other Farm'})
        other = self.env['agriculture.crop.cycle'].create({
            'farm_id': other_farm.id, 'crop_id': self.crop.id, 'area': 1,
            'plot_id': self.env['agriculture.plot'].create({'name': 'X', 'farm_id': other_farm.id, 'area': 1}).id,
            'date_sowing_planned': '2026-11-01', 'date_harvest_planned': '2027-03-01'})
        other.action_confirm()
        mine, foreign = self._activity(), self._activity(cycle=other)
        Activity = self.env['agriculture.field.activity'].with_user(self.worker)
        self.assertEqual(Activity.search([('id', 'in', (mine + foreign).ids)]), mine)
        with self.assertRaises(AccessError):
            foreign.with_user(self.worker).action_done()
        viewer = new_test_user(self.env, 'field_viewer', 'agriculture_basic.group_agri_viewer')
        self.farm.user_ids += viewer
        with self.assertRaises(AccessError):
            mine.with_user(viewer).action_done()

    # ------------------------------------------------------------------ #94, #97
    def test_irrigation(self):
        activity = self._activity('irrigation', irrigation_method='drip', irrigation_hours=2)
        with self.assertRaises(UserError):
            activity.action_done()
        with self.assertRaises(ValidationError):
            activity.water_used = -1
        activity.water_used = 30
        activity.action_done()
        self._activity('irrigation', water_used=20).action_done()
        self._activity('irrigation', water_used=99)
        self.assertEqual((self.cycle.irrigation_count, self.cycle.water_used, self.cycle.water_per_acre), (2, 50, 10))

    # ------------------------------------------------------------------ #98, #99
    def test_scouting(self):
        Scouting = self.env['agriculture.scouting'].with_user(self.worker)
        finding = Scouting.create({
            'cycle_id': self.cycle.id, 'issue_type': 'pest', 'issue': 'Aphids', 'severity': 'high', 'incidence': 15})
        self.assertTrue(finding.name.startswith('SCT/'))
        self.assertEqual((finding.farm_id, self.cycle.scouting_open_count), (self.farm, 1))
        with self.assertRaises(ValidationError):
            finding.incidence = 101
        finding.action_close()
        self.assertEqual((finding.state, self.cycle.scouting_open_count), ('closed', 0))

    # ------------------------------------------------------------------ #108, #110, #111
    def test_seed_rate_suggests_the_quantity(self):
        form = Form(self.env['agriculture.field.activity'])
        form.type_id = self.env.ref('agriculture_basic.activity_type_sowing')
        self.assertEqual(form.name, form.type_id.name)
        form.cycle_id = self.cycle
        with form.input_ids.new() as line:
            line.product_id = self.wheat_seed
            self.assertEqual(line.quantity, 200, "40 per acre on 5 acres")
            line.quantity = 210
        self.assertEqual(form.save().input_ids.quantity, 210)

    def test_seed_of_another_crop_is_refused(self):
        crop = self.crop.copy({'name': 'Barley'})
        self.wheat_seed.agri_crop_id = crop
        activity = self._activity(products=[(self.wheat_seed, 5)])
        with self.assertRaises(UserError):
            activity.action_done()
        varieties = self.env['agriculture.crop.variety'].create([
            {'name': name, 'crop_id': self.crop.id} for name in ('HD-2967', 'Sonalika')])
        with self.assertRaises(ValidationError):
            self.wheat_seed.agri_variety_id = varieties[0]
        self.wheat_seed.write({'agri_crop_id': self.crop.id, 'agri_variety_id': varieties[0].id})
        self.cycle.variety_id = varieties[1]
        with self.assertRaises(UserError):
            activity.action_done()
        self.cycle.variety_id = varieties[0]
        activity.action_done()
        self.assertEqual(self.cycle.seed_line_count, 1)
        usage = self.env['agriculture.field.activity.input'].with_user(self.worker).search(
            self.cycle.action_view_seed_usage()['domain'])
        self.assertEqual((usage.product_id, usage.quantity, usage.variety_id), (self.wheat_seed, 5, varieties[0]))

    def test_seed_stock(self):
        main = self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id), ('id', '!=', self.farm.warehouse_id.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(self.wheat_seed, main.lot_stock_id, 70)
        self.env.invalidate_all()
        self.assertEqual(self.wheat_seed.agri_on_hand, 570)
        self.assertEqual(self.wheat_seed.with_user(self.worker).agri_on_hand, 500, "Only the assigned farm")

    # ------------------------------------------------------------------ #112, #113
    def test_farm_user_logs_hours_of_the_team(self):
        activity = self._activity('weeding').with_user(self.worker)
        form = Form(activity)
        with form.timesheet_ids.new() as line:
            line.employee_id = self.env['hr.employee'].with_user(self.worker).browse(self.employee.id)
            line.unit_amount = 6
        form.save()
        line = activity.timesheet_ids
        self.assertEqual((line.agri_cycle_id, line.name, activity.timesheet_hours), (self.cycle, 'weeding', 6))
        self.assertEqual(line.sudo().project_id, self.env.company.agri_project_id)
        line.unit_amount = 7
        activity.action_done()
        activity.write({'timesheet_ids': [Command.create({'employee_id': self.employee.id, 'unit_amount': 1})]})
        self.assertEqual(self.env['project.project'].search_count(
            [('id', '=', self.env.company.agri_project_id.id)]), 1)
        self._refresh()
        self.assertEqual(self.cycle.timesheet_hours, 8)
        self.assertEqual(self.cycle.total_cost, 80, "The hours are charged to the crop cycle")
        with self.assertRaises(ValidationError):
            line.unit_amount = 0
        line.unlink()
        self.assertEqual(self.cycle.timesheet_hours, 1)
        # hours of another project stay closed
        project = self.env['project.project'].sudo().create({'name': 'Office', 'allow_timesheets': True})
        office = self.env['account.analytic.line'].sudo().create(
            {'name': 'Paperwork', 'employee_id': self.employee.id, 'project_id': project.id, 'unit_amount': 1})
        with self.assertRaises(AccessError):
            office.with_user(self.worker).unit_amount = 5

    def test_quantities_of_products_are_not_hours(self):
        # Odoo writes the employee of the user on every analytic line
        self.env['hr.employee'].sudo().create({'name': 'Office', 'user_id': self.worker.id})
        activity = self._activity(products=[(self.wheat_seed, 40)], timesheet_ids=[
            Command.create({'employee_id': self.employee.id, 'unit_amount': 6})])
        activity.with_user(self.worker).action_done()
        self._refresh()
        cost = self.env['account.analytic.line'].search([
            ('agri_activity_id', '=', activity.id), ('agri_category', '=', 'input')])
        self.assertEqual(cost.unit_amount, 40)
        self.assertEqual((activity.timesheet_hours, self.cycle.timesheet_hours), (6, 6))
        lines = self.env['account.analytic.line'].with_user(self.worker).search(
            self.cycle.action_view_timesheets()['domain'])
        self.assertEqual(lines.employee_id, self.employee)
        self.assertEqual(len(lines), 1)

    def test_hours_on_a_harvest(self):
        self.cycle.action_start_growing()
        harvest = self.env['agriculture.harvest'].with_user(self.worker).create({
            'cycle_id': self.cycle.id,
            'timesheet_ids': [Command.create({'employee_id': self.employee.id, 'unit_amount': 3})]})
        self.assertEqual((harvest.timesheet_hours, self.cycle.timesheet_hours), (3, 3))
        action = self.cycle.action_view_timesheets()
        self.assertEqual(self.env['account.analytic.line'].with_user(self.worker).search(action['domain']),
                         harvest.timesheet_ids)

    def test_workers_action(self):
        action = self.env['hr.employee'].with_user(self.worker).action_view_agri_workers()
        self.assertEqual(action['res_model'], 'hr.employee.public')
        self.assertIn(self.employee.id, self.env[action['res_model']].with_user(self.worker).search(action['domain']).ids)

    def test_seed_kept_by_lot_needs_its_lot(self):
        seed = self.env['product.product'].create(
            {'name': 'Lot Seed', 'agri_type': 'seed', 'is_storable': True, 'tracking': 'lot', 'standard_price': 2})
        lot = self.env['stock.lot'].create({'name': 'L1', 'product_id': seed.id})
        self.env['stock.quant']._update_available_quantity(seed, self.stock, 10, lot_id=lot)
        activity = self._activity(products=[(seed, 4)])
        with self.assertRaises(UserError):
            activity.with_user(self.worker).action_done()
        activity.input_ids.lot_id = lot
        activity.with_user(self.worker).action_done()
        self._refresh()
        self.assertEqual((self._on_hand(seed), self.cycle.total_cost), (6, 8))

    def test_status_only_changes_through_the_buttons(self):
        """A Farm User cannot write a status, so a harvest is never received into stock twice."""
        self.cycle.action_start_growing()
        grade = self.env['agriculture.grade'].create({'name': 'Status Grade', 'code': 'ST'})
        vals = {'cycle_id': self.cycle.id, 'line_ids': [Command.create({'grade_id': grade.id, 'qty': 100})]}
        Harvest = self.env['agriculture.harvest'].with_user(self.worker)
        harvest = Harvest.create(vals)
        with self.assertRaises(UserError):
            harvest.write({'state': 'done'})
        harvest.action_done()
        with self.assertRaises(UserError):
            harvest.write({'state': 'draft'})
        harvest.action_done()
        product = harvest.sudo().product_id.with_context(location=self.stock.id)
        self.assertEqual((harvest.state, product.qty_available), ('done', 100))
        with self.assertRaises(UserError):
            Harvest.with_context(default_state='done').create({'cycle_id': self.cycle.id})
        draft_cycle = self.other_cycle.copy().with_user(self.worker)
        for state in ('growing', 'closed'):
            with self.assertRaises(UserError):
                draft_cycle.write({'state': state})
        self.assertEqual((draft_cycle.state, draft_cycle.analytic_account_id.id), ('draft', False))
