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

WORKER_TYPES = [('permanent', 'Permanent'), ('casual', 'Casual / Daily'), ('contractor', 'Contractor')]


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    agri_is_worker = fields.Boolean(string='Farm Worker', help='Hours on the farm are logged for farm workers.')
    agri_worker_type = fields.Selection(WORKER_TYPES, string='Worker Type')
    agri_farm_id = fields.Many2one('agriculture.farm', string='Home Farm', check_company=True)

    @api.model
    def action_view_agri_workers(self):
        """The farm workers; whoever has no rights on employees reads their public card."""
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Farm Workers"),
            'res_model': 'hr.employee' if self.browse().has_access('read') else 'hr.employee.public',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('agri_is_worker', '=', True)],
            'context': {'default_agri_is_worker': True},
        }


class HrEmployeePublic(models.Model):
    # farm users have no rights on employees: they choose a worker through the public employee
    _inherit = 'hr.employee.public'

    agri_is_worker = fields.Boolean(string='Farm Worker', readonly=True)
    agri_worker_type = fields.Selection(WORKER_TYPES, string='Worker Type', readonly=True)
    agri_farm_id = fields.Many2one('agriculture.farm', string='Home Farm', readonly=True)


class ResCompany(models.Model):
    _inherit = 'res.company'

    agri_project_id = fields.Many2one(
        'project.project', string='Farm Work Project', copy=False,
        help='The project that holds the hours of the farm workers. It is created with the first hours.')

    def _get_agri_project(self):
        self.ensure_one()
        company = self.sudo()
        if not company.agri_project_id:
            company.agri_project_id = self.env['project.project'].sudo().with_company(self).create({
                'name': self.env._("Farm Work"), 'company_id': self.id, 'allow_timesheets': True})
        return company.agri_project_id


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    agri_harvest_id = fields.Many2one(
        'agriculture.harvest', string='Harvest', copy=False, index='btree_not_null')
    agri_cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', compute='_compute_agri_cycle_id', store=True,
        index='btree_not_null')

    @api.depends('agri_activity_id.cycle_id', 'agri_harvest_id.cycle_id')
    def _compute_agri_cycle_id(self):
        for line in self:
            line.agri_cycle_id = line.agri_activity_id.cycle_id or line.agri_harvest_id.cycle_id

    def _is_agri_timesheet(self):
        """Hours stand on a project. An employee says nothing: Odoo fills in the one of the user on every line,
        the cost of the products used included."""
        self.ensure_one()
        return bool(self.project_id and (self.agri_activity_id or self.agri_harvest_id))

    @api.constrains('unit_amount', 'project_id', 'agri_activity_id', 'agri_harvest_id')
    def _check_agri_hours(self):
        if any(line._is_agri_timesheet() and line.unit_amount <= 0 for line in self):
            raise ValidationError(self.env._("The hours worked must be greater than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('employee_id') or vals.get('project_id'):
                continue
            for name in ('agri_activity_id', 'agri_harvest_id'):
                if vals.get(name):
                    source = self.env[self._fields[name].comodel_name].browse(vals[name])
                    vals['project_id'] = source.company_id._get_agri_project().id
                    vals['name'] = vals.get('name') or source.name
                    break
        return super().create(vals_list)

    def _check_can_write(self, values):
        # farm users keep the hours of the whole team; the access rules limit them to their own farms
        lines = self
        if self.env.user.has_group('agriculture_basic.group_agri_user'):
            lines = self.filtered(lambda line: not line._is_agri_timesheet())
        return super(AccountAnalyticLine, lines)._check_can_write(values)


class AgricultureTimesheetMixin(models.AbstractModel):
    _name = 'agriculture.timesheet.mixin'
    _description = 'Hours of Farm Workers'

    timesheet_hours = fields.Float(string='Hours Worked', compute='_compute_timesheet_hours')

    def _compute_timesheet_hours(self):
        for record in self:
            record.timesheet_hours = sum(
                record.sudo().timesheet_ids.filtered(
                    lambda line: line.project_id or not line._origin).mapped('unit_amount'))


class AgricultureFieldActivity(models.Model):
    _name = 'agriculture.field.activity'
    _inherit = ['agriculture.field.activity', 'agriculture.timesheet.mixin']

    timesheet_ids = fields.One2many(
        'account.analytic.line', 'agri_activity_id', domain=[('project_id', '!=', False)])

    @api.depends('timesheet_ids.unit_amount')
    def _compute_timesheet_hours(self):
        return super()._compute_timesheet_hours()

    @api.model
    def _get_fields_open_when_done(self):
        # hours are often written down after the work
        return super()._get_fields_open_when_done() | {'timesheet_ids'}


class AgricultureHarvest(models.Model):
    _name = 'agriculture.harvest'
    _inherit = ['agriculture.harvest', 'agriculture.timesheet.mixin']

    timesheet_ids = fields.One2many(
        'account.analytic.line', 'agri_harvest_id', domain=[('project_id', '!=', False)])

    @api.depends('timesheet_ids.unit_amount')
    def _compute_timesheet_hours(self):
        return super()._compute_timesheet_hours()


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    timesheet_hours = fields.Float(string='Hours Worked', compute='_compute_timesheet_hours')

    @api.depends('field_activity_ids.timesheet_hours', 'harvest_ids.timesheet_hours')
    def _compute_timesheet_hours(self):
        for cycle in self:
            cycle.timesheet_hours = (
                sum(cycle.field_activity_ids.mapped('timesheet_hours'))
                + sum(cycle.harvest_ids.mapped('timesheet_hours')))

    def action_view_timesheets(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_agri_timesheet')
        action['domain'] = [('project_id', '!=', False), ('agri_cycle_id', '=', self.id)]
        action['context'] = {}
        return action
