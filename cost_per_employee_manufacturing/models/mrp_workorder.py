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


class MrpWorkorder(models.Model):
    """Inherit MRP Workorder to link operator/employee to work orders."""

    _inherit = "mrp.workorder"

    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        default=lambda self: self.env.user.employee_id,
        help="Employee who performed this work order",
    )
    workcenter_employee_ids = fields.Many2many(
        "hr.employee",
        compute="_compute_workcenter_employee_ids",
        string="Work Center Employees",
        help="Employees configured for this work center",
    )

    @api.depends("workcenter_id", "workcenter_id.cost_per_employee_ids.employee_id")
    def _compute_workcenter_employee_ids(self):
        for record in self:
            if record.workcenter_id and record.workcenter_id.cost_per_employee_ids:
                record.workcenter_employee_ids = (
                    record.workcenter_id.cost_per_employee_ids.mapped("employee_id")
                )
            else:
                record.workcenter_employee_ids = False

    def button_start(self, *args, **kwargs):
        res = super().button_start(*args, **kwargs)
        for record in self:
            if not record.employee_id and self.env.user.employee_id:
                record.employee_id = self.env.user.employee_id
        return res

    def button_finish(self, *args, **kwargs):
        res = super().button_finish(*args, **kwargs)
        for record in self:
            if not record.employee_id and self.env.user.employee_id:
                record.employee_id = self.env.user.employee_id
        return res
