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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AgricultureFieldActivity(models.Model):
    _inherit = 'agriculture.field.activity'

    cycle_state = fields.Selection(related='cycle_id.state', string='Crop Cycle Status')

    # ------------------------------------------------ one job at a time
    @api.constrains('state', 'timesheet_ids', 'equipment_usage_ids')
    def _check_workers_and_machines_free(self):
        # sudo: the worker or the machine can be busy on a farm this user does not see
        for activity in self.sudo().filtered(lambda a: a.state == 'in_progress'):
            workers = activity.timesheet_ids.employee_id
            machines = activity.equipment_usage_ids.equipment_id
            busy = self.sudo().search([
                ('id', '!=', activity.id), ('state', '=', 'in_progress'),
                '|', ('timesheet_ids.employee_id', 'in', workers.ids),
                ('equipment_usage_ids.equipment_id', 'in', machines.ids),
            ], limit=1)
            if busy:
                names = ((workers & busy.timesheet_ids.employee_id).mapped('name')
                         + (machines & busy.equipment_usage_ids.equipment_id).mapped('name'))
                raise ValidationError(self.env._(
                    "%(activity)s cannot be in progress: %(names)s is still busy on %(other)s (%(cycle)s). "
                    "Complete that activity first.",
                    activity=activity.name, names=', '.join(names), other=busy.name, cycle=busy.cycle_id.name))

    # ------------------------------------------------ no new plans on a closed crop cycle
    @api.constrains('state', 'cycle_id')
    def _check_cycle_not_closed(self):
        for activity in self:
            if activity.state == 'planned' and activity.cycle_id.state == 'closed':
                raise ValidationError(self.env._(
                    "Crop cycle %s is closed: its field activities cannot be planned.", activity.cycle_id.name))

    # ------------------------------------------------ cost of the hours
    def action_done(self):
        res = super().action_done()
        self._sync_work_cost()
        return res

    def action_reopen(self):
        res = super().action_reopen()
        self._sync_work_cost()
        return res

    def _sync_work_cost(self):
        self.sudo().equipment_usage_ids._sync_work_cost()
        self.sudo().timesheet_ids._sync_work_cost()


class AgricultureHarvest(models.Model):
    _inherit = 'agriculture.harvest'

    def action_done(self):
        res = super().action_done()
        self.sudo().equipment_usage_ids._sync_work_cost()
        self.sudo().timesheet_ids._sync_work_cost()
        return res


class AgricultureWorkCostMixin(models.AbstractModel):
    """Hours that cost the crop cycle once their field activity or harvest is Done.

    The cost is an analytic line of the crop cycle only (no journal entry), so the Actual Cost of the crop cycle
    and of its budget follow. Hours that change later change that line; hours that are deleted remove it."""
    _name = 'agriculture.work.cost.mixin'
    _description = 'Cost of Hours on the Crop Cycle'

    work_cost_line_id = fields.Many2one(
        'account.analytic.line', string='Cost on the Crop Cycle', copy=False, readonly=True, ondelete='set null',
        index='btree_not_null')

    def _get_work_cost(self):
        """(field activity or harvest, cost category, label, amount) of these hours."""
        raise NotImplementedError

    def _sync_work_cost(self):
        # sudo: farm users have no accounting rights
        for hours in self.sudo():
            work, category, label, amount = hours._get_work_cost()
            line = hours.work_cost_line_id
            field = 'agri_harvest_id' if work._name == 'agriculture.harvest' else 'agri_activity_id'
            if line and (work.state != 'done' or not amount or line[field] != work):
                line.unlink()
                line = line.browse()
            if work.state != 'done' or not amount:
                continue
            if not line:
                hours.work_cost_line_id = self.env['agriculture.helper'].with_company(work.company_id).post_line(
                    work.cycle_id.sudo().analytic_account_id, label, -amount, hours.date, work.company_id,
                    category=category, extra={field: work.id})
            elif (line.name, line.amount, line.date) != (label, -amount, hours.date):
                line.write({'name': label, 'amount': -amount, 'date': hours.date})


class AgricultureEquipmentUsage(models.Model):
    _name = 'agriculture.equipment.usage'
    _inherit = ['agriculture.equipment.usage', 'agriculture.work.cost.mixin']

    def _get_work_cost(self):
        self.ensure_one()
        work = self.activity_id or self.harvest_id
        return work, 'equipment', f"{work.name}: {self.equipment_id.name}", self.cost

    @api.model_create_multi
    def create(self, vals_list):
        usages = super().create(vals_list)
        usages._sync_work_cost()
        return usages

    def write(self, vals):
        res = super().write(vals)
        if {'hours', 'rate', 'equipment_id', 'date', 'activity_id', 'harvest_id'} & vals.keys():
            self._sync_work_cost()
        return res

    def unlink(self):
        lines = self.sudo().work_cost_line_id
        res = super().unlink()
        lines.unlink()
        return res


class AccountAnalyticLine(models.Model):
    _name = 'account.analytic.line'
    _inherit = ['account.analytic.line', 'agriculture.work.cost.mixin']

    def _get_work_cost(self):
        """Odoo values a timesheet at the hourly cost of the employee."""
        self.ensure_one()
        work = self.agri_activity_id or self.agri_harvest_id
        return work, 'labour', f"{work.name}: {self.employee_id.name}", -self.amount

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.filtered(lambda line: line._is_agri_timesheet())._sync_work_cost()
        return lines

    def write(self, vals):
        res = super().write(vals)
        # Odoo writes the amount again when the hours or the employee change
        if {'amount', 'date', 'agri_activity_id', 'agri_harvest_id'} & vals.keys():
            self.filtered(lambda line: line._is_agri_timesheet())._sync_work_cost()
        return res

    def unlink(self):
        lines = self.sudo().work_cost_line_id - self
        res = super().unlink()
        if lines:
            lines.unlink()
        return res
