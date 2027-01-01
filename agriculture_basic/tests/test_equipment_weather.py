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

from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged
from odoo.tools import mute_logger

from .test_crop_finance import CropFinanceCommon


@tagged('post_install', '-at_install')
class TestEquipmentWeather(CropFinanceCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        for feature in ('equipment', 'weather'):
            cls.env.ref('agriculture_basic.group_agri_viewer').implied_ids += cls.env.ref(
                f'agriculture_basic.group_feature_{feature}')
        cls.other_farm = cls.env['agriculture.farm'].create({'name': 'Other Farm'})
        cls.tractor = cls.env['maintenance.equipment'].create({
            'name': 'Tractor', 'category_id': cls.env.ref('agriculture_basic.equipment_category_tractor').id,
            'agri_hourly_rate': 600})
        cls.worker = new_test_user(cls.env, 'machine_worker', 'agriculture_basic.group_agri_user')
        cls.viewer = new_test_user(cls.env, 'machine_viewer', 'agriculture_basic.group_agri_viewer')
        cls.manager = new_test_user(cls.env, 'machine_manager', 'agriculture_basic.group_agri_manager')
        cls.farm.user_ids += cls.worker + cls.viewer
        # Odoo only makes a maintenance team for the first company
        cls.env['maintenance.team'].sudo().create({'name': 'Workshop', 'company_id': cls.env.company.id})
        cls.activity = cls.env['agriculture.field.activity'].create({
            'name': 'Ploughing', 'cycle_id': cls.cycle.id,
            'type_id': cls.env.ref('agriculture_basic.activity_type_land_prep').id})

    def _usage(self, user=None, **vals):
        return self.env['agriculture.equipment.usage'].with_user(user or self.env.user).create({
            'equipment_id': self.tractor.id, 'cycle_id': self.cycle.id, 'hours': 3, **vals})

    def _request(self, user=None, **vals):
        return self.env['maintenance.request'].with_user(user or self.env.user).create({
            'name': 'Oil leak', 'equipment_id': self.tractor.id, **vals})

    # ------------------------------------------------------------------ #102
    def test_weather_log(self):
        Log = self.env['agriculture.weather.log'].with_user(self.worker)
        log = Log.create({'farm_id': self.farm.id, 'temp_min': 18, 'temp_max': 31, 'rainfall': 12, 'humidity': 60})
        self.assertEqual(log.date, self.today)
        Log.create({'farm_id': self.farm.id, 'date': self.today - timedelta(days=1), 'temp_min': -3, 'temp_max': 4})
        self.env['agriculture.weather.log'].create({'farm_id': self.other_farm.id})
        self.assertEqual(Log.search_count([]), 2, "Only the farms of the user")
        self.assertEqual(self.farm.weather_log_count, 2)
        action = self.farm.with_user(self.worker).action_view_weather_logs()
        self.assertEqual(action['context'], {'default_farm_id': self.farm.id})
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            Log.create({'farm_id': self.farm.id})
        for wrong in ({'temp_max': 10}, {'humidity': 101}, {'rainfall': -1}, {'wind_speed': -1}):
            with self.assertRaises(ValidationError):
                log.write(wrong)
        with self.assertRaises(AccessError):
            Log.create({'farm_id': self.other_farm.id, 'date': '2026-01-01'})
        with self.assertRaises(AccessError):
            log.with_user(self.viewer).rainfall = 1
        with self.assertRaises(AccessError):
            log.unlink()

    # ------------------------------------------------------------------ #116
    def test_machinery_is_odoo_equipment(self):
        self.assertTrue(self.tractor.agri_equipment, "The farm category ticks it")
        printer = self.env['maintenance.equipment'].sudo().create({'name': 'Office Printer'})
        self.assertFalse(printer.agri_equipment)
        with self.assertRaises(ValidationError):
            self._usage(equipment_id=printer.id)
        machine = self.env['maintenance.equipment'].with_user(self.manager).with_context(
            default_agri_equipment=True).create({'name': 'Sprayer', 'agri_hourly_rate': 50})
        self.assertTrue(machine.agri_equipment)
        with self.assertRaises(AccessError):
            machine.with_user(self.worker).agri_hourly_rate = 1
        with self.assertRaises(ValidationError):
            machine.agri_hourly_rate = -1

    def test_machine_stays_on_its_farms(self):
        self.tractor.agri_farm_ids = self.other_farm
        with self.assertRaises(ValidationError):
            self._usage(self.worker)
        self.tractor.agri_farm_ids += self.farm
        self.assertEqual(self._usage(self.worker).farm_id, self.farm)
        # the form of the machine opens for someone who does not see all of its farms
        self.env.invalidate_all()
        self.assertEqual(self.tractor.with_user(self.worker).web_read(
            {'agri_farm_ids': {'fields': {'display_name': {}}}})[0]['agri_farm_ids'],
            [{'id': self.farm.id, 'display_name': self.farm.display_name}])

    # ------------------------------------------------------------------ #117
    def test_usage_on_an_activity(self):
        with Form(self.activity.with_user(self.worker)) as form:
            with form.equipment_usage_ids.new() as line:
                line.equipment_id = self.tractor
                self.assertEqual(line.rate, 600)
                line.hours = 3
                self.assertEqual(line.cost, 1800)
        usage = self.activity.equipment_usage_ids
        self.assertEqual((usage.cycle_id, usage.farm_id, usage.cost), (self.cycle, self.farm, 1800))
        self.assertTrue(usage.name.startswith('EQU/'))
        self.activity.with_user(self.worker).action_done()
        # written down after the work
        self.activity.with_user(self.worker).write({'equipment_usage_ids': [
            Command.create({'equipment_id': self.tractor.id, 'hours': 1.5})]})
        self._refresh()
        self.assertEqual((self.cycle.machine_hours, self.tractor.agri_hours_used), (4.5, 4.5))
        self.assertEqual(self.cycle.total_cost, 2700, "The hours are charged to the crop cycle")
        self.tractor.agri_hourly_rate = 700
        self.assertEqual(usage.rate, 600, "A new rate is for new records")
        with self.assertRaises(UserError):
            self.tractor.unlink()

    def test_usage_on_a_harvest_and_by_itself(self):
        self.cycle.action_start_growing()
        harvest = self.env['agriculture.harvest'].create({
            'cycle_id': self.cycle.id, 'equipment_usage_ids': [
                Command.create({'equipment_id': self.tractor.id, 'hours': 2, 'rate': 500})]})
        self.assertEqual((harvest.equipment_usage_ids.cycle_id, harvest.equipment_usage_ids.cost), (self.cycle, 1000))
        with Form(self.env['agriculture.equipment.usage'].with_user(self.worker)) as form:
            form.cycle_id = self.cycle
            form.equipment_id = self.tractor
            form.hours = 4
        self.assertEqual(form.record.cost, 2400)
        self.assertEqual(self.cycle.machine_hours, 6)
        action = self.cycle.action_view_equipment_usage()
        self.assertEqual(self.env['agriculture.equipment.usage'].search_count(action['domain']), 2)

    def test_usage_checks(self):
        for wrong in ({'hours': 0}, {'hours': 25}, {'rate': -1}):
            with self.assertRaises(ValidationError):
                self._usage(**wrong)
        usage = self._usage(activity_id=self.activity.id)
        with self.assertRaises(ValidationError):
            usage.cycle_id = self.other_cycle
        self.activity.cycle_id = self.other_cycle
        self.assertEqual(usage.cycle_id, self.other_cycle, "The hours follow the activity")
        with self.assertRaises(AccessError):
            self._usage(self.viewer)

    def test_usage_of_other_farms_is_hidden(self):
        cycle = self.env['agriculture.crop.cycle'].create({
            'farm_id': self.other_farm.id, 'crop_id': self.crop.id, 'area': 1,
            'plot_id': self.env['agriculture.plot'].create(
                {'name': 'X', 'farm_id': self.other_farm.id, 'area': 1}).id,
            'date_sowing_planned': '2026-11-01', 'date_harvest_planned': '2027-03-01'})
        cycle.action_confirm()
        mine, foreign = self._usage(), self._usage(cycle_id=cycle.id)
        found = self.env['agriculture.equipment.usage'].with_user(self.worker).search([('id', 'in', (mine + foreign).ids)])
        self.assertEqual(found, mine)
        self.env.invalidate_all()
        self.assertEqual(self.tractor.with_user(self.worker).agri_hours_used, 3)

    # ------------------------------------------------------------------ #119
    def test_repairs_are_maintenance_requests(self):
        self.assertEqual(self.tractor.agri_status, 'available')
        with Form(self.env['maintenance.request'].with_user(self.worker),
                  'agriculture_basic.view_maintenance_request_form_farm') as form:
            form.name = 'Oil leak'
            form.equipment_id = self.tractor
            form.agri_cost = 250
        repair = form.record
        self.assertEqual((repair.maintenance_type, self.tractor.agri_status), ('corrective', 'repair'))
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_agri_maintenance_request')
        self.assertIn('agri_equipment', action['domain'])
        repair.stage_id = self.env.ref('maintenance.stage_3')
        self.assertEqual(self.tractor.agri_status, 'available', "Repaired")
        repair.stage_id = self.env.ref('maintenance.stage_1')
        self.assertEqual(self.tractor.agri_status, 'repair')
        repair.state = 'done'
        self.assertEqual(self.tractor.agri_status, 'available')
        self._request(maintenance_type='preventive', agri_cost=100)
        self._request(agri_cost=999, state='cancelled')
        self.assertEqual((self.tractor.agri_status, self.tractor.agri_repair_cost), ('available', 350))

    def test_requests_seen_by_farm_users(self):
        printer = self.env['maintenance.equipment'].sudo().create({'name': 'Office Printer'})
        elsewhere = self.env['maintenance.equipment'].create(
            {'name': 'Pump', 'agri_equipment': True, 'agri_farm_ids': [Command.set(self.other_farm.ids)]})
        ours = self._request()
        paper_jam = self.env['maintenance.request'].sudo().create({
            'name': 'Paper jam',
            'equipment_id': printer.id
        })
        requests = ours + paper_jam + self._request(equipment_id=elsewhere.id)
        Request = self.env['maintenance.request']
        self.assertEqual(Request.with_user(self.worker).search([('id', 'in', requests.ids)]), ours)
        self.assertEqual(len(Request.with_user(self.manager).search([('id', 'in', requests.ids)])), 2)
        with self.assertRaises(AccessError):
            ours.with_user(self.viewer).agri_cost = 5
