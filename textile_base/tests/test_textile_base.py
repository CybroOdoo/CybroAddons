# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import date
from unittest.mock import patch

from dateutil.relativedelta import relativedelta
from psycopg2 import IntegrityError

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestTextileBase(TransactionCase):
    """Cover fabric types, recurrence, work centers, products, and hooks."""

    @classmethod
    def setUpClass(cls):
        """Prepare equipment, work center, product, and partner records."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.team = cls.env['maintenance.team'].create({'name': 'Textile Maintenance'})
        cls.workcenter_a = cls.env['mrp.workcenter'].create({'name': 'Loom Line A'})
        cls.workcenter_b = cls.env['mrp.workcenter'].create({'name': 'Loom Line B'})
        cls.equipment = cls.env['maintenance.equipment'].create({
            'name': 'Air Jet Loom 01',
            'asset_no': 'AJL-001',
            'maintenance_team_id': cls.team.id,
            'technician_user_id': cls.env.user.id,
        })
        cls.recurring_type = cls.env['equipment.recurring.type'].create({
            'name': 'Lubrication Check',
            'description': 'Regular oil and bearing inspection.',
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'Textile Buyer Co',
            'is_customer': True,
        })

    def test_01_fabric_type_unique_name(self):
        """Fabric types enforce case-insensitive unique names."""
        fabric = self.env['textile.fabric.type'].create({'name': 'Organic Cotton', 'code': 'OC'})
        self.assertTrue(fabric.active)
        with self.assertRaises(ValidationError):
            self.env['textile.fabric.type'].create({'name': '  organic cotton  '})

    def test_02_recurring_schedule_messages_and_dates(self):
        """Recurring schedules compute messages, weekdays, and next dates."""
        schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 2,
            'interval_type': 'weeks',
            'mon': True,
            'wed': True,
            'next_schedule_date': date(2026, 12, 21),
        })
        self.assertIn('Monday', schedule.recurring_message)
        self.assertIn('Wednesday', schedule.recurring_message)
        self.assertEqual(schedule._get_selected_python_weekdays(), [0, 2])
        self.assertEqual(schedule._compute_next_date(date(2026, 12, 21)), date(2026, 12, 23))
        self.assertEqual(schedule._compute_next_date(date(2026, 12, 23)), date(2027, 1, 4))

        schedule.write({'interval_type': 'months', 'interval_number': 1})
        self.assertEqual(schedule.recurring_message, 'Every 1 month')
        self.assertEqual(schedule._compute_next_date(date(2026, 12, 21)), date(2027, 1, 21))

        with mute_logger('odoo.sql_db'), self.env.cr.savepoint(), self.assertRaises(IntegrityError):
            self.env['equipment.recurring.schedule'].create({
                'equipment_id': self.equipment.id,
                'recurring_type_id': self.recurring_type.id,
                'interval_number': 0,
            })

    def test_03_recurring_schedule_generation_and_cron(self):
        """Activity generation and cron create requests and advance dates."""
        today = fields.Date.context_today(self.env.user)
        due_schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 3,
            'interval_type': 'days',
            'next_schedule_date': today,
            'notes': 'Inspect air nozzles.',
        })
        future_schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 1,
            'interval_type': 'months',
            'next_schedule_date': today + relativedelta(days=10),
        })
        self.env['equipment.recurring.schedule']._cron_generate_recurring_activities()
        self.assertEqual(due_schedule.last_schedule_date, today)
        self.assertEqual(due_schedule.next_schedule_date, today + relativedelta(days=3))
        self.assertFalse(future_schedule.last_schedule_date)

        requests = self.env['maintenance.request'].search([('recurring_schedule_id', '=', due_schedule.id)])
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests.maintenance_type, 'preventive')
        self.assertEqual(requests.maintenance_team_id, self.team)
        self.assertEqual(requests.asset_no, 'AJL-001')

    def test_04_equipment_age_summary_counts_and_actions(self):
        """Equipment computes age, summaries, activity counts, and actions."""
        today = fields.Date.context_today(self.equipment)
        self.equipment.purchase_date = today - relativedelta(years=1, months=2, days=5)
        self.equipment._compute_equipment_age()
        self.assertIn('Year', self.equipment.equipment_age)

        self.equipment.install_date = today + relativedelta(days=2)
        self.equipment._compute_equipment_age()
        self.assertFalse(self.equipment.equipment_age)

        self.equipment.install_date = today
        self.equipment._compute_equipment_age()
        self.assertEqual(self.equipment.equipment_age, '0 Days')

        self.assertFalse(self.equipment.recurring_frequency_label)
        empty_wizard_action = self.equipment.action_open_recurring_frequency_wizard()
        self.assertEqual(empty_wizard_action['res_model'], 'equipment.recurring.frequency.wizard')
        self.assertTrue(empty_wizard_action['context']['default_sun'])

        schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_type': 'weeks',
            'interval_number': 1,
            'next_schedule_date': today,
        })
        self.equipment.invalidate_recordset()
        self.assertEqual(self.equipment.recurring_frequency_label, 'Weekly')

        new_date = today + relativedelta(days=7)
        self.equipment.next_schedule_date = new_date
        self.assertEqual(schedule.next_schedule_date, new_date)

        new_type = self.env['equipment.recurring.type'].create({'name': 'Belt Tension'})
        self.equipment.recurring_type_id = new_type
        self.equipment._onchange_recurring_type_id()
        self.assertEqual(schedule.recurring_type_id, new_type)

        filled_action = self.equipment.action_open_recurring_frequency_wizard()
        self.assertEqual(filled_action['context']['default_frequency'], 'weeks')
        self.assertEqual(filled_action['context']['default_recurring_type_id'], new_type.id)

        unassigned_req = self.env['maintenance.request'].create({
            'name': 'Unassigned Check',
            'equipment_id': self.equipment.id,
        })
        unassigned_req.user_ids = [Command.clear()]
        admin = self.env.ref('base.user_admin')
        assigned_req = self.env['maintenance.request'].create({
            'name': 'Assigned Check',
            'equipment_id': self.equipment.id,
        })
        assigned_req.user_ids = [Command.set([admin.id])]
        self.assertFalse(unassigned_req.user_ids)
        self.assertTrue(assigned_req.user_ids)
        self.equipment._compute_activity_counts()
        self.assertEqual(self.equipment.open_activity_count, 2)
        self.assertEqual(self.equipment.unassigned_activity_count, 1)
        self.assertEqual(self.equipment.closed_activity_count, 0)

        act_action = self.equipment.action_view_equipment_activities()
        self.assertEqual(act_action['res_model'], 'maintenance.request')
        self.assertEqual(act_action['domain'], [('equipment_id', '=', self.equipment.id)])

        self.equipment.action_delete_recurring()
        self.assertFalse(self.equipment.recurring_line_ids)
        self.assertFalse(self.equipment.recurring_type_id)

    def test_05_recurring_frequency_wizard(self):
        """Wizard validates inputs and saves recurring schedules."""
        wizard = self.env['equipment.recurring.frequency.wizard'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'frequency': 'weeks',
            'interval_number': 2,
            'mon': True,
            'fri': True,
        })
        self.assertEqual(wizard.interval_unit_label, 'week(s)')
        self.assertGreaterEqual(wizard._compute_initial_next_date(), fields.Date.context_today(wizard))
        result = wizard.action_save()
        self.assertEqual(result['type'], 'ir.actions.act_window_close')
        self.assertEqual(len(self.equipment.recurring_line_ids), 1)

        wizard.write({'frequency': 'months', 'interval_number': 3})
        self.assertEqual(wizard.interval_unit_label, 'month(s)')
        wizard.action_save()
        self.assertEqual(len(self.equipment.recurring_line_ids), 1)
        self.assertEqual(self.equipment.recurring_line_ids.interval_type, 'months')
        self.assertEqual(self.equipment.recurring_line_ids.interval_number, 3)

        bad_interval_wizard = self.env['equipment.recurring.frequency.wizard'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 0,
        })
        with self.assertRaises(ValidationError):
            bad_interval_wizard.action_save()

        self.env['equipment.recurring.type'].search([]).write({'active': False})
        self.equipment.recurring_type_id = False
        no_type_wizard = self.env['equipment.recurring.frequency.wizard'].create({
            'equipment_id': self.equipment.id,
            'interval_number': 1,
        })
        with self.assertRaises(ValidationError):
            no_type_wizard.action_save()

    def test_06_workcenter_equipment_sync(self):
        """Work center equipment syncs workcenter_id and stays unique."""
        self.env['ir.config_parameter'].sudo().set_bool(
            'textile_knitting.enable_batch_assignment',
            False,
        )
        self.workcenter_a._compute_is_batch_assignment_enabled()
        self.assertFalse(self.workcenter_a.is_batch_assignment_enabled)

        self.env['ir.config_parameter'].sudo().set_bool(
            'textile_knitting.enable_batch_assignment',
            True,
        )
        self.workcenter_a._compute_is_batch_assignment_enabled()
        self.assertTrue(self.workcenter_a.is_batch_assignment_enabled)

        line = self.env['mrp.workcenter.equipment'].create({
            'workcenter_id': self.workcenter_a.id,
            'equipment_id': self.equipment.id,
        })
        self.assertEqual(self.equipment.workcenter_id, self.workcenter_a)

        line.write({'workcenter_id': self.workcenter_b.id})
        self.assertEqual(self.equipment.workcenter_id, self.workcenter_b)

        with mute_logger('odoo.sql_db'), self.env.cr.savepoint(), self.assertRaises(IntegrityError):
            self.env['mrp.workcenter.equipment'].create({
                'workcenter_id': self.workcenter_b.id,
                'equipment_id': self.equipment.id,
            })

        line.unlink()
        self.assertFalse(self.equipment.workcenter_id)

    def test_07_product_template_defaults_and_immutability(self):
        """Product templates derive defaults without mutating caller dicts."""
        yarn_categ = self.env.ref('textile_base.product_category_yarn')
        yarn_categ.default_textile_process = 'spinning'
        caller_vals = {
            'name': 'Test Yarn Immutability',
            'is_material': True,
            'categ_id': yarn_categ.id,
        }
        snapshot = dict(caller_vals)
        product = self.env['product.template'].create(caller_vals)
        self.assertEqual(caller_vals, snapshot)
        self.assertTrue(product.purchase_ok)
        self.assertTrue(product.is_storable)
        self.assertEqual(product.material_type, 'yarn')

        child_categ = self.env['product.category'].create({
            'name': 'Combed Yarn Sub',
            'parent_id': yarn_categ.id,
        })
        self.assertEqual(product._get_material_type_from_category(child_categ), 'yarn')
        self.assertFalse(product._get_material_type_from_category(self.env['product.category']))

        greige_categ = self.env.ref('textile_base.product_category_greige_fabric')
        product.write({'categ_id': greige_categ.id})
        self.assertEqual(product.material_type, 'greige_fabric')

        onchange_product = self.env['product.template'].new({
            'name': 'Onchange Sample',
            'categ_id': yarn_categ.id,
            'is_material': True,
            'type': 'consu',
            'is_storable': False,
        })
        onchange_product._onchange_categ_id_textile_process()
        onchange_product._onchange_categ_id_material_type()
        onchange_product._onchange_is_material_defaults()
        self.assertEqual(onchange_product.textile_process_type, 'spinning')
        self.assertEqual(onchange_product.material_type, 'yarn')
        self.assertTrue(onchange_product.is_storable)

    def test_08_sale_constraints_and_planning_hook(self):
        """Sales lines reject negative dimensions and trigger planning hook."""
        product = self.env['product.product'].create({
            'name': 'Knitted Fabric Sample',
            'type': 'consu',
            'is_material': True,
            'material_type': 'greige_fabric',
            'textile_process_type': 'knitting',
        })
        with self.assertRaises(ValidationError):
            self.env['sale.order'].create({
                'partner_id': self.partner.id,
                'order_line': [Command.create({
                    'product_id': product.id,
                    'textile_gsm': -10.0,
                })],
            })

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'is_textile_order': True,
            'order_line': [Command.create({
                'product_id': product.id,
                'textile_gsm': 180.0,
                'textile_width': 60.0,
            })],
        })
        self.assertTrue(order.has_textile_lines)
        self.assertTrue(order.action_create_textile_plannings())

        self.env['ir.config_parameter'].sudo().set_bool(
            'textile_base.auto_create_textile_planning',
            True,
        )
        with patch.object(
            type(order),
            'action_create_textile_plannings',
            autospec=True,
            return_value=True,
        ) as mock_plan:
            order.action_confirm()
            mock_plan.assert_called_once()

    def test_09_purchase_catalog_domain_and_clear_home_action(self):
        """Material PO restricts catalog and helper clears home action."""
        po = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'is_material_po': True,
        })
        domain_str = str(po._get_product_catalog_domain())
        self.assertIn('is_material', domain_str)

        customer_action = self.env.ref('textile_base.textile_customer_action')
        user = self.env['res.users'].create({
            'name': 'Legacy Home User',
            'login': 'legacy_home_user_test',
            'email': 'legacy_home@example.com',
            'action_id': customer_action.id,
        })
        self.env['res.users']._clear_legacy_customer_home_action()
        self.assertFalse(user.action_id)

    def test_10_demo_purchase_loader_idempotent(self):
        """Purchase demo loader creates or recovers demo POs idempotently."""
        if not self.env.ref('textile_base.demo_material_yarn', raise_if_not_found=False):
            self.skipTest('Demo data not installed in this database.')
        self.env['purchase.order']._load_textile_purchase_demo()
        po, created = self.env['purchase.order']._ensure_demo_material_po(
            'textile_base.demo_po_draft_rfq',
            {},
            confirm=False,
        )
        self.assertTrue(po.is_material_po)
        self.assertFalse(created)

    def test_11_action_generate_activity(self):
        """Generating activity creates one request per schedule."""
        today = fields.Date.context_today(self.env.user)
        future_date = today + relativedelta(days=5)
        technician = new_test_user(
            self.env, login='textile_loom_technician', groups='maintenance.group_equipment_manager',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)],
        )
        self.equipment.technician_user_id = technician
        dated_schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 2,
            'interval_type': 'weeks',
            'next_schedule_date': future_date,
            'notes': 'Replace heald wires.',
        })
        default_schedule = self.env['equipment.recurring.schedule'].create({
            'equipment_id': self.equipment.id,
            'recurring_type_id': self.recurring_type.id,
            'interval_number': 10,
            'interval_type': 'days',
        })
        schedules = dated_schedule | default_schedule

        requests = schedules.action_generate_activity()

        self.assertEqual(len(requests), 2)
        self.assertEqual(requests.recurring_schedule_id, schedules)
        dated_request = requests.filtered(lambda r: r.recurring_schedule_id == dated_schedule)
        self.assertEqual(dated_request.name, 'Air Jet Loom 01 - Lubrication Check')
        self.assertEqual(dated_request.maintenance_type, 'preventive')
        self.assertEqual(dated_request.recurring_type_id, self.recurring_type)
        self.assertEqual(dated_request.schedule_date.date(), future_date)
        self.assertEqual(dated_request.maintenance_team_id, self.team)
        self.assertIn(technician, dated_request.user_ids)
        self.assertIn('Replace heald wires.', str(dated_request.description))
        self.assertEqual(dated_schedule.last_schedule_date, future_date)
        self.assertEqual(dated_schedule.next_schedule_date, future_date + relativedelta(weeks=2))
        self.assertEqual(default_schedule.last_schedule_date, today)
        self.assertEqual(default_schedule.next_schedule_date, today + relativedelta(days=10))
