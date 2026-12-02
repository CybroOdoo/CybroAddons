# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1) It is forbidden to publish, distribute, sublicense, or
#    sell copies of the Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
#    CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT
#    OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR
#    THE USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################
from datetime import timedelta
from odoo import fields
from odoo.tests import common, tagged


@tagged('post_install', '-at_install')
class TestMrpProductionCost(common.TransactionCase):
    """Test cost per hour calculation on MRP production orders."""

    def setUp(self):
        super().setUp()
        self.env = self.env(context=dict(self.env.context, tracking_disable=True))

        # First operator
        self.user_operator1 = self.env['res.users'].create({
            'name': 'Operator One',
            'login': 'operator_one_cost',
            'email': 'op1@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_user').id, self.env.ref('base.group_user').id])]
        })
        self.employee1 = self.env['hr.employee'].create({
            'name': 'Employee One',
            'user_id': self.user_operator1.id,
            'hour_per_cost': 50.0,
        })
        self.user_operator1.employee_id = self.employee1.id

        # Second operator
        self.user_operator2 = self.env['res.users'].create({
            'name': 'Operator Two',
            'login': 'operator_two_cost',
            'email': 'op2@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_user').id, self.env.ref('base.group_user').id])]
        })
        self.employee2 = self.env['hr.employee'].create({
            'name': 'Employee Two',
            'user_id': self.user_operator2.id,
            'hour_per_cost': 30.0,
        })
        self.user_operator2.employee_id = self.employee2.id

        # Viewer / Admin user with no employee or different rate
        self.user_admin = self.env['res.users'].create({
            'name': 'Admin Viewer',
            'login': 'admin_viewer_cost',
            'email': 'admin_view@example.com',
            'group_ids': [(6, 0, [self.env.ref('mrp.group_mrp_manager').id, self.env.ref('base.group_user').id])]
        })

        self.workcenter1 = self.env['mrp.workcenter'].create({
            'name': 'Workcenter Assembly',
        })
        self.workcenter2 = self.env['mrp.workcenter'].create({
            'name': 'Workcenter Finishing',
        })

        # Register employees on respective work centers
        self.env['cost.per.employee'].create({
            'employee_id': self.employee1.id,
            'mrp_workcenter_id': self.workcenter1.id,
        })
        self.env['cost.per.employee'].create({
            'employee_id': self.employee2.id,
            'mrp_workcenter_id': self.workcenter2.id,
        })

        self.product = self.env['product.product'].create({
            'name': 'Manufactured Desk',
            'is_storable': True,
        })
        self.component = self.env['product.product'].create({
            'name': 'Wood Planks',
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
                    'name': 'Assembly Operation',
                    'workcenter_id': self.workcenter1.id,
                    'time_cycle_manual': 60,
                }),
                (0, 0, {
                    'name': 'Finishing Operation',
                    'workcenter_id': self.workcenter2.id,
                    'time_cycle_manual': 60,
                })
            ]
        })

        self.production = self.env['mrp.production'].create({
            'product_id': self.product.id,
            'uom_id': self.product.uom_id.id,
            'product_qty': 1.0,
            'bom_id': self.bom.id,
        })

    def test_cost_per_hour_computation_single_operator(self):
        """Test cost calculation with a single assigned operator."""
        self.production.action_confirm()
        self.assertEqual(len(self.production.workorder_ids), 2)

        wo1 = self.production.workorder_ids[0]
        wo1.employee_id = self.employee1
        wo1.duration = 120.0  # 2 hours * $50/hr = $100

        wo2 = self.production.workorder_ids[1]
        wo2.duration = 0.0

        self.production._compute_cost_per_hour()
        self.assertEqual(self.production.cost_per_hour, 100.0)

    def test_cost_per_hour_multi_operator_different_workcenters(self):
        """Test multi-operator calculation across different work centers."""
        self.production.action_confirm()
        wo1, wo2 = self.production.workorder_ids[0], self.production.workorder_ids[1]

        # Operator 1 on Workcenter 1: 60 min * $50/hr = $50
        wo1.employee_id = self.employee1
        wo1.duration = 60.0

        # Operator 2 on Workcenter 2: 120 min * $30/hr = $60
        wo2.employee_id = self.employee2
        wo2.duration = 120.0

        self.production._compute_cost_per_hour()
        # Total = $50 + $60 = $110
        self.assertEqual(self.production.cost_per_hour, 110.0)

    def test_recompute_independent_of_logged_in_user(self):
        """Verify that triggering recompute as another user does NOT alter the stored cost."""
        self.production.action_confirm()
        wo1 = self.production.workorder_ids[0]
        wo1.employee_id = self.employee1
        wo1.duration = 60.0  # $50.0

        self.production.workorder_ids[1].duration = 0.0
        self.production._compute_cost_per_hour()
        self.assertEqual(self.production.cost_per_hour, 50.0)

        # Now recompute with admin_user who has no employee record
        production_as_admin = self.production.with_user(self.user_admin)
        production_as_admin._compute_cost_per_hour()
        self.assertEqual(
            production_as_admin.cost_per_hour,
            50.0,
            "Cost per hour should stay stable regardless of who triggers the recompute."
        )

    def test_productivity_time_ids_multi_operator(self):
        """Test calculation when work orders log time through productivity time tracking."""
        self.production.action_confirm()
        wo1 = self.production.workorder_ids[0]

        # Productivity loss
        loss = self.env['mrp.workcenter.productivity.loss'].search([('loss_type', '=', 'productive')], limit=1)
        if not loss:
            loss = self.env['mrp.workcenter.productivity.loss'].create({
                'name': 'Productive Test',
                'loss_type': 'productive',
                'sequence': 1,
            })

        now = fields.Datetime.now()
        # Time log by Operator 1 on WO1 (60 min)
        self.env['mrp.workcenter.productivity'].create({
            'workorder_id': wo1.id,
            'workcenter_id': self.workcenter1.id,
            'user_id': self.user_operator1.id,
            'loss_id': loss.id,
            'date_start': now - timedelta(hours=1),
            'date_end': now,
        })

        self.production.workorder_ids[1].duration = 0.0
        self.production._compute_cost_per_hour()
        self.assertEqual(self.production.cost_per_hour, 50.0)
