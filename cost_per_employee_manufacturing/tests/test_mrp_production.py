# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0 (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED “AS IS”, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NON INFRINGEMENT. IN NO EVENT SHALL
#    THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,DAMAGES OR OTHER
#    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,ARISING
#    FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
#    DEALINGS IN THE SOFTWARE.
#
# ###############################################################################
from odoo.tests import common, tagged


@tagged('post_install', '-at_install')
class TestMrpProductionCost(common.TransactionCase):

    def setUp(self):
        super().setUp()
        self.env = self.env(context=dict(self.env.context, tracking_disable=True))
        
        self.test_user = self.env['res.users'].create({
            'name': 'Test User Cost',
            'login': 'test_user_cost',
            'email': 'test_user_cost@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_manager').id, self.env.ref('base.group_user').id])]
        })
        
        self.test_employee = self.env['hr.employee'].create({
            'name': 'Test Employee',
            'user_id': self.test_user.id,
            'hour_per_cost': 50.0,
        })
        self.test_user.employee_id = self.test_employee.id
        
        self.workcenter = self.env['mrp.workcenter'].create({
            'name': 'Test Workcenter',
        })
        
        self.env['cost.per.employee'].create({
            'employee_id': self.test_employee.id,
            'mrp_workcenter_id': self.workcenter.id,
        })
        
        self.product = self.env['product.product'].create({
            'name': 'Test Final Product',
            'is_storable': True,
        })
        self.component = self.env['product.product'].create({
            'name': 'Test Component',
            'is_storable': True,
        })
        
        self.bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.product.product_tmpl_id.id,
            'product_qty': 1.0,
            'type': 'normal',
            'bom_line_ids': [
                (0, 0, {'product_id': self.component.id, 'product_qty': 1.0})
            ],
            'operation_ids': [
                (0, 0, {
                    'name': 'Test Operation',
                    'workcenter_id': self.workcenter.id,
                    'time_cycle_manual': 60,
                })
            ]
        })
        
        self.production = self.env['mrp.production'].create({
            'product_id': self.product.id,
            'product_uom_id': self.product.uom_id.id,
            'product_qty': 1.0,
            'bom_id': self.bom.id,
        })

    def test_cost_per_hour_computation(self):
        """Test the cost per hour computation for an employee."""
        self.production.action_confirm()
        self.production = self.production.with_user(self.test_user)
        
        self.assertTrue(self.production.workorder_ids, "Workorders should be created")
        workorder = self.production.workorder_ids[0]
        workorder.duration = 120.0
        
        self.production._compute_cost_per_hour()
        
        # 50.0 per hour * (120 min / 60) = 100.0
        self.assertEqual(self.production.cost_per_hour, 100.0, "Cost per hour computation failed.")

    def test_cost_per_hour_multiple_workorders(self):
        """Test cost computation sums across all matching work orders."""
        other_workcenter = self.env['mrp.workcenter'].create({
            'name': 'Second Workcenter',
        })
        multi_bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.product.product_tmpl_id.id,
            'product_qty': 1.0,
            'type': 'normal',
            'bom_line_ids': [
                (0, 0, {'product_id': self.component.id, 'product_qty': 1.0}),
            ],
            'operation_ids': [
                (0, 0, {
                    'name': 'Operation 1',
                    'workcenter_id': self.workcenter.id,
                    'time_cycle_manual': 60,
                }),
                (0, 0, {
                    'name': 'Operation 2',
                    'workcenter_id': other_workcenter.id,
                    'time_cycle_manual': 30,
                }),
            ],
        })
        multi_production = self.env['mrp.production'].create({
            'product_id': self.product.id,
            'product_uom_id': self.product.uom_id.id,
            'product_qty': 1.0,
            'bom_id': multi_bom.id,
        })
        multi_production.action_confirm()
        self.assertEqual(len(multi_production.workorder_ids), 2)

        multi_production = multi_production.with_user(self.test_user)
        multi_production.workorder_ids[0].duration = 60.0
        multi_production.workorder_ids[1].duration = 30.0

        # Employee is only in the first workcenter: 50.0 * (60 / 60) = 50.0
        multi_production._compute_cost_per_hour()
        self.assertEqual(multi_production.cost_per_hour, 50.0)

        # Assign employee to the second workcenter too: 50.0 + (50.0 * 30 / 60) = 75.0
        self.env['cost.per.employee'].sudo().create({
            'employee_id': self.test_employee.id,
            'mrp_workcenter_id': other_workcenter.id,
        })
        multi_production._compute_cost_per_hour()
        self.assertEqual(multi_production.cost_per_hour, 75.0)

    def test_cost_per_hour_uses_worker_time_logs(self):
        """Test cost uses actual time-log workers and stays unchanged across users."""
        second_user = self.env['res.users'].create({
            'name': 'Second Cost User',
            'login': 'second_cost_user',
            'email': 'second_cost_user@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_manager').id, self.env.ref('base.group_user').id])],
        })
        second_employee = self.env['hr.employee'].create({
            'name': 'Second Employee',
            'user_id': second_user.id,
            'hour_per_cost': 80.0,
        })
        self.env['cost.per.employee'].create({
            'employee_id': second_employee.id,
            'mrp_workcenter_id': self.workcenter.id,
        })
        third_user = self.env['res.users'].create({
            'name': 'Third Non-Worker User',
            'login': 'third_cost_user',
            'email': 'third_cost_user@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_manager').id, self.env.ref('base.group_user').id])],
        })

        mo = self.env['mrp.production'].create({
            'product_id': self.product.id,
            'product_uom_id': self.product.uom_id.id,
            'product_qty': 1.0,
            'bom_id': self.bom.id,
        })
        mo.action_confirm()
        workorder = mo.workorder_ids[0]

        # Worker 1 logs 60 min (50.0/hr = 50.0), Worker 2 logs 30 min (80.0/hr = 40.0)
        workorder.with_user(self.test_user).duration = 60.0
        workorder.with_user(second_user).duration = 90.0

        # Non-HR worker recomputing must not raise AccessError and must sum both workers
        mo.with_user(self.test_user)._compute_cost_per_hour()
        self.assertEqual(mo.cost_per_hour, 90.0)

        # Recomputing as an unrelated user must preserve the workers' cost
        mo.with_user(third_user)._compute_cost_per_hour()
        self.assertEqual(mo.cost_per_hour, 90.0)
