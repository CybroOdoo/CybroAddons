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
from odoo import api, fields, models


class MrpProduction(models.Model):
    """Adding fields to mrp production"""

    _inherit = "mrp.production"

    cost_per_hour = fields.Float(
        compute="_compute_cost_per_hour",
        store=True,
        string="Total Employee Cost",
        help="Total employee labor cost calculated for this manufacturing order",
    )

    @api.depends(
        "workorder_ids",
        "workorder_ids.duration",
        "workorder_ids.time_ids",
        "workorder_ids.time_ids.duration",
        "workorder_ids.time_ids.user_id",
        "workorder_ids.workcenter_id.cost_per_employee_ids",
        "workorder_ids.workcenter_id.cost_per_employee_ids.cost",
    )
    def _compute_cost_per_hour(self):
        """Calculate employee labor cost across work orders based on assigned operators."""
        for record in self:
            total_cost = 0.0
            for work_order in record.workorder_ids:
                workcenter = work_order.workcenter_id
                if not workcenter or not workcenter.cost_per_employee_ids:
                    continue
                rates_by_employee = {
                    cpe.employee_id.id: cpe.cost or cpe.employee_id.hour_per_cost or 0.0
                    for cpe in workcenter.cost_per_employee_ids
                }
                # Calculate from productivity time logs if operators are assigned
                logged_cost = 0.0
                has_valid_logs = False
                for time_log in work_order.time_ids:
                    emp = time_log.user_id.employee_id
                    if emp and emp.id in rates_by_employee:
                        logged_cost += rates_by_employee[emp.id] * (time_log.duration / 60.0)
                        has_valid_logs = True

                if has_valid_logs:
                    total_cost += logged_cost
                else:
                    # Fallback to work order's assigned employee or last working user
                    emp = work_order.employee_id or work_order.last_working_user_id.employee_id
                    if emp and emp.id in rates_by_employee:
                        total_cost += rates_by_employee[emp.id] * (work_order.duration / 60.0)
            record.cost_per_hour = total_cost