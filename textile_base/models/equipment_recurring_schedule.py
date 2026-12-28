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
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class EquipmentRecurringSchedule(models.Model):
    """Recurring preventive maintenance schedule linked to equipment."""

    _name = 'equipment.recurring.schedule'
    _description = 'Equipment Recurring Maintenance Schedule'
    _order = 'next_schedule_date, id'

    equipment_id = fields.Many2one(
        'maintenance.equipment',
        required=True,
        ondelete='cascade',
    )
    recurring_type_id = fields.Many2one(
        'equipment.recurring.type',
        required=True,
    )
    interval_number = fields.Integer(string='Repeat Every', default=1, required=True)
    interval_type = fields.Selection(
        selection=[
            ('days', 'Days'),
            ('weeks', 'Weeks'),
            ('months', 'Months'),
            ('years', 'Years'),
        ],
        string='Interval Unit',
        default='months',
        required=True,
    )
    next_schedule_date = fields.Date(
        required=True,
        default=fields.Date.context_today,
    )
    last_schedule_date = fields.Date(readonly=True)
    maintenance_team_id = fields.Many2one(
        'maintenance.team',
        related='equipment_id.maintenance_team_id',
        store=True,
        readonly=False,
    )
    technician_user_id = fields.Many2one(
        'res.users',
        string='Responsible',
        related='equipment_id.technician_user_id',
        store=True,
        readonly=False,
    )
    active = fields.Boolean(default=True)
    notes = fields.Text()
    sun = fields.Boolean()
    mon = fields.Boolean()
    tue = fields.Boolean()
    wed = fields.Boolean()
    thu = fields.Boolean()
    fri = fields.Boolean()
    sat = fields.Boolean()
    recurring_message = fields.Char(
        compute='_compute_recurring_message',
        store=True,
    )

    _interval_number_positive = models.Constraint(
        'CHECK(interval_number > 0)',
        'Repeat interval must be strictly positive.',
    )

    @api.depends('interval_type', 'interval_number', 'sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat')
    def _compute_recurring_message(self):
        """Build a readable summary describing the recurrence cadence."""
        unit_singular = {
            'days': 'day',
            'weeks': 'week',
            'months': 'month',
            'years': 'year',
        }
        day_labels = [
            ('sun', 'Sunday'),
            ('mon', 'Monday'),
            ('tue', 'Tuesday'),
            ('wed', 'Wednesday'),
            ('thu', 'Thursday'),
            ('fri', 'Friday'),
            ('sat', 'Saturday'),
        ]
        for rec in self:
            count = rec.interval_number or 1
            unit = unit_singular.get(rec.interval_type, 'month')
            unit_text = unit if count == 1 else f'{unit}s'
            every_text = f'Every {count} {unit_text}'
            if rec.interval_type == 'weeks':
                selected = [label for field_name, label in day_labels if rec[field_name]]
                if selected:
                    rec.recurring_message = f'Every {", ".join(selected)} - {every_text}'
                    continue
            rec.recurring_message = every_text

    def _get_selected_python_weekdays(self):
        """Return sorted Python weekday ints (Mon=0..Sun=6) for schedule."""
        self.ensure_one()
        mapping = [
            ('mon', 0), ('tue', 1), ('wed', 2), ('thu', 3),
            ('fri', 4), ('sat', 5), ('sun', 6),
        ]
        return sorted(idx for fname, idx in mapping if self[fname])

    def _compute_next_date(self, current_date):
        """Compute the next occurrence date after current_date."""
        self.ensure_one()
        if self.interval_type == 'weeks':
            weekdays = self._get_selected_python_weekdays()
            if weekdays:
                cur_wd = current_date.weekday()
                later = [wd for wd in weekdays if wd > cur_wd]
                if later:
                    return current_date + relativedelta(days=(later[0] - cur_wd))
                days_to_first_next_week = (7 - cur_wd) + weekdays[0] + 7 * max(0, (self.interval_number or 1) - 1)
                return current_date + relativedelta(days=days_to_first_next_week)
        delta_kwargs = {self.interval_type: self.interval_number}
        return current_date + relativedelta(**delta_kwargs)

    def action_generate_activity(self):
        """Create preventive maintenance requests and advance dates."""
        maintenance_request_model = self.env['maintenance.request']
        today = fields.Date.context_today(self)
        created_requests = maintenance_request_model
        for schedule in self:
            equipment = schedule.equipment_id
            vals = {
                'name': f'{equipment.name} - {schedule.recurring_type_id.name}',
                'equipment_id': equipment.id,
                'company_id': equipment.company_id.id,
                'maintenance_type': 'preventive',
                'recurring_schedule_id': schedule.id,
                'recurring_type_id': schedule.recurring_type_id.id,
                'schedule_date': fields.Datetime.to_datetime(schedule.next_schedule_date or today),
                'description': schedule.notes or False,
            }
            if schedule.maintenance_team_id:
                vals['maintenance_team_id'] = schedule.maintenance_team_id.id
            if schedule.technician_user_id:
                vals['user_ids'] = [fields.Command.set([schedule.technician_user_id.id])]
            created_requests |= maintenance_request_model.create(vals)
            base_date = schedule.next_schedule_date or today
            schedule.write({
                'last_schedule_date': base_date,
                'next_schedule_date': schedule._compute_next_date(base_date),
            })
        return created_requests

    @api.model
    def _cron_generate_recurring_activities(self):
        """Generate maintenance requests for all active schedules due today."""
        today = fields.Date.context_today(self)
        due_schedules = self.search([
            ('active', '=', True),
            ('next_schedule_date', '<=', today),
            ('equipment_id.active', '=', True),
        ])
        if due_schedules:
            due_schedules.action_generate_activity()
