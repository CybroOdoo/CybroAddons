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
#############################################################################
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError

# Hospital role -> the security group it grants to the employee's user.
HOSPITAL_ROLE_GROUPS = {
    'doctor': 'medico_hospital_management.group_hospital_doctor',
    'nurse': 'medico_hospital_management.group_hospital_nurse',
    'receptionist': 'medico_hospital_management.group_hospital_receptionist',
    'lab_technician': 'medico_hospital_management.group_hospital_lab_technician',
    'pharmacist': 'medico_hospital_management.group_hospital_pharmacist',
    'billing': 'medico_hospital_management.group_hospital_billing',
    'manager': 'medico_hospital_management.group_hospital_manager',
}

# Hospital role -> default department XML ID
HOSPITAL_ROLE_DEPARTMENTS = {
    'doctor': 'medico_hospital_management.dept_doctors',
    'nurse': 'medico_hospital_management.dept_nursing',
    'receptionist': 'hr.dep_administration',
    'lab_technician': 'medico_hospital_management.dept_laboratory',
    'pharmacist': 'medico_hospital_management.dept_pharmacy',
    'billing': 'medico_hospital_management.dept_billing',
    'manager': 'medico_hospital_management.dept_hospital_management',
}

# Every clinical record's doctor points at an employee holding the Doctor
# role; import this rather than repeating the literal.
DOCTOR_DOMAIN = [('hospital_role', '=', 'doctor')]


class HrEmployee(models.Model):
    """Hospital staff are employees - there is no separate person model for
    any role.

    The employee already links the person to a user, a work contact and a
    company, so the hospital role lives here: setting it grants the matching
    hospital group to the employee's user. Doctors additionally carry their
    medical profile (specializations, license, consultation fee) on these same
    fields, and every clinical record's ``doctor_id`` points straight at the
    employee.

    None of the hospital fields below are restricted to HR officers: clinical
    staff have to read the doctor on an appointment, and invoicing reads the
    consultation fee. Core keeps every genuinely private employee field behind
    ``groups="hr.group_hr_user"``, so granting the hospital groups read access
    to ``hr.employee`` (see security/ir.access.csv) exposes the public
    employee fields and these, and nothing else.
    """

    _inherit = 'hr.employee'

    hospital_role = fields.Selection(
        selection=[
            ('doctor', 'Doctor'),
            ('nurse', 'Nurse'),
            ('receptionist', 'Receptionist'),
            ('lab_technician', 'Lab Technician'),
            ('pharmacist', 'Pharmacist'),
            ('billing', 'Billing Officer'),
            ('manager', 'Hospital Manager'),
        ],
        string='Hospital Role',
        tracking=True,
        index=True,
        help="Grants the matching Hospital Management access group to the "
             "employee's related user.",
    )
    hospital_ref = fields.Char(
        string='Staff ID',
        copy=False,
        readonly=True,
        index=True,
        help="Reference assigned when the employee takes a hospital role.",
    )

    # === MEDICAL PROFILE (doctors) === #
    specialization_ids = fields.Many2many(
        comodel_name='hospital.specialization',
        string='Specializations',
    )
    qualification = fields.Char(string='Qualification')
    experience_years = fields.Integer(string='Years of Experience')
    license_number = fields.Char(string='Medical License No.')
    # hr.employee's own currency_id is restricted to HR officers, so the fee
    # carries its own - a receptionist raising the consultation invoice has to
    # be able to read it.
    hospital_currency_id = fields.Many2one(
        comodel_name='res.currency',
        string='Fee Currency',
        related='company_id.currency_id',
        readonly=True,
    )
    consultation_fee = fields.Monetary(
        string='Consultation Fee',
        currency_field='hospital_currency_id',
    )
    hospital_note = fields.Text(string='Hospital Notes')

    appointment_ids = fields.One2many(
        comodel_name='hospital.appointment',
        inverse_name='doctor_id',
        string='Appointments',
    )
    appointment_count = fields.Integer(
        compute='_compute_appointment_count',
        string='Total Appointments',
    )

    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        """Compute the total number of appointments for this doctor."""
        for employee in self:
            employee.appointment_count = len(employee.appointment_ids)

    @api.model
    def _get_default_department_for_role(self, role):
        """Return the default hr.department record for the given hospital role."""
        if not role:
            return self.env['hr.department']
        xml_id = HOSPITAL_ROLE_DEPARTMENTS.get(role)
        if xml_id:
            dept = self.env.ref(xml_id, raise_if_not_found=False)
            if dept:
                return dept
        # Fallback search by standard department name
        fallback_names = {
            'doctor': ['Doctors', 'Doctor', 'Medical'],
            'nurse': ['Nursing', 'Nurse', 'Nurses'],
            'receptionist': ['Administration', 'Reception', 'Front Desk'],
            'lab_technician': ['Laboratory', 'Lab'],
            'pharmacist': ['Pharmacy'],
            'billing': ['Billing & Accounts', 'Billing', 'Accounts', 'Finance'],
            'manager': ['Hospital Management', 'Management', 'Administration'],
        }
        names = fallback_names.get(role, [])
        if names:
            dept = self.env['hr.department'].search([('name', 'in', names)], limit=1)
            if dept:
                return dept
        return self.env['hr.department']

    @api.model
    def _get_all_default_departments(self):
        """Return recordset of all default departments for hospital roles."""
        dept_ids = []
        for xml_id in HOSPITAL_ROLE_DEPARTMENTS.values():
            dept = self.env.ref(xml_id, raise_if_not_found=False)
            if dept:
                dept_ids.append(dept.id)
        return self.env['hr.department'].browse(dept_ids)

    @api.onchange('hospital_role')
    def _onchange_hospital_role_department(self):
        """Automatically populate department when hospital_role is set or changed."""
        if self.hospital_role:
            default_dept = self._get_default_department_for_role(self.hospital_role)
            if default_dept:
                all_defaults = self._get_all_default_departments()
                if not self.department_id or self.department_id in all_defaults:
                    self.department_id = default_dept

    @api.model_create_multi
    def create(self, vals_list):
        """Create employees, enforce hospital role assignment security, auto-populate department, and assign staff reference."""
        if any(vals.get('hospital_role') for vals in vals_list):
            self._check_hospital_role_access()

        for vals in vals_list:
            role = vals.get('hospital_role')
            if role and not vals.get('department_id'):
                default_dept = self._get_default_department_for_role(role)
                if default_dept:
                    vals['department_id'] = default_dept.id

        to_create = []
        updated_employees = self.browse()
        for vals in vals_list:
            user_id = vals.get('user_id')
            company_id = vals.get('company_id') or self.env.company.id
            if user_id:
                existing = self.search([
                    ('user_id', '=', user_id),
                    ('company_id', '=', company_id),
                ], limit=1)
                if existing:
                    existing.write(vals)
                    updated_employees |= existing
                    continue
            to_create.append(vals)

        created_employees = super().create(to_create) if to_create else self.browse()
        all_employees = created_employees | updated_employees
        for employee in all_employees.filtered('hospital_role'):
            employee._assign_hospital_ref()
            employee._apply_hospital_role(old_role=False, old_user=self.env['res.users'])
        return all_employees

    def write(self, vals):
        """Update employee, enforce hospital role security, auto-populate department if needed, and synchronize security groups."""
        if 'hospital_role' in vals and vals.get('hospital_role') and 'department_id' not in vals:
            default_dept = self._get_default_department_for_role(vals['hospital_role'])
            if default_dept:
                all_defaults = self._get_all_default_departments()
                for emp in self:
                    if not emp.department_id or emp.department_id in all_defaults:
                        super(HrEmployee, emp).write({'department_id': default_dept.id})

        if 'hospital_role' not in vals and 'user_id' not in vals:
            return super().write(vals)
        previous = {
            emp.id: (emp.sudo().hospital_role, emp.user_id) for emp in self
        }
        if 'hospital_role' in vals or any(role for role, _user in previous.values()):
            self._check_hospital_role_access()
        res = super().write(vals)
        for employee in self:
            old_role, old_user = previous[employee.id]
            if (old_role, old_user) != (employee.sudo().hospital_role, employee.user_id):
                employee._assign_hospital_ref()
                employee._apply_hospital_role(old_role, old_user)
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_has_medical_records(self) -> None:
        """Block deletion of an employee already referenced by clinical
        records. Removing a doctor who has appointments, visits,
        prescriptions or lab requests would orphan those records, so
        archiving is required instead.
        """
        doctors = self.filtered(lambda e: e.hospital_role == 'doctor')
        if not doctors:
            return
        blocking_models = {
            'hospital.appointment': _("appointments"),
            'hospital.opd': _("OPD consultations"),
            'hospital.ipd': _("IPD admissions"),
            'hospital.prescription': _("prescriptions"),
            'hospital.lab.request': _("lab requests"),
        }
        for model_name, label in blocking_models.items():
            if self.env[model_name].sudo().search_count(
                [('doctor_id', 'in', doctors.ids)], limit=1
            ):
                raise UserError(_(
                    "You cannot delete a doctor that has %(label)s. "
                    "Archive the employee instead.",
                    label=label,
                ))

    def _check_hospital_role_access(self) -> None:
        """Hospital roles hand out access groups: only hospital managers may
        assign them or move them to another user."""
        if (
            self.env.su
            or self.env.context.get('syncing_hospital_role')
            or self.env.user.has_group('base.group_system')
            or self.env.user.has_group('medico_hospital_management.group_hospital_manager')
        ):
            return
        raise AccessError(_("Only Hospital Managers can change hospital roles or "
                            "the user of an employee holding one."))

    def _assign_hospital_ref(self) -> None:
        """A staff reference, once, the first time a role is taken."""
        self.ensure_one()
        employee = self.sudo()
        if employee.hospital_role and not employee.hospital_ref:
            employee.hospital_ref = self.env['ir.sequence'].next_by_code(
                'hospital.staff'
            ) or False

    def _apply_hospital_role(self, old_role, old_user) -> None:
        """Move the role's group from the old user/role to the current ones."""
        if self.env.context.get('syncing_hospital_role'):
            return
        self.ensure_one()
        employee = self.sudo()
        if old_role and old_user:
            old_user.sudo().with_context(syncing_hospital_role=True).group_ids = [
                fields.Command.unlink(self.env.ref(HOSPITAL_ROLE_GROUPS[old_role]).id)
            ]
        if employee.hospital_role and employee.user_id:
            employee.user_id.with_context(syncing_hospital_role=True).group_ids = [
                fields.Command.link(self.env.ref(HOSPITAL_ROLE_GROUPS[employee.hospital_role]).id)
            ]

    # === BOOKABLE TIME === #
    # Half an hour: what one appointment occupies on the booking screen.
    _HOSPITAL_SLOT_MINUTES = 30
    # Fallback window for an employee whose schedule says nothing (see below).
    _HOSPITAL_DEFAULT_DAY = (8, 18)

    def _hospital_slots_in(self, start_dt, stop_dt, slot, tz, out):
        """Append every whole `slot` that fits in [start_dt, stop_dt) to
        `out`, keyed by local day."""
        cursor = start_dt.astimezone(tz)
        stop = stop_dt.astimezone(tz)
        while cursor + slot <= stop:
            out[cursor.strftime('%Y-%m-%d')].append(cursor.hour + cursor.minute / 60)
            cursor += slot

    def get_hospital_booking_slots(self, date_from, date_to, slot_minutes=None):
        """The times each of these employees can be booked at, day by day.

        Availability comes from the employee's Working Schedule
        (``resource_calendar_id``) rather than a fixed office day, so a
        doctor who works Tue/Thu afternoons is only offered then. Odoo's own
        resource layer does the work - it already folds in a two-week or
        otherwise period-limited calendar and any time off recorded against
        the resource.

        Slots run from the start of each working period, so a schedule
        starting at 08:15 offers 08:15, 08:45, ...; only slots that fit
        inside the period are offered.

        An employee with no schedule at all is "fully flexible" to the
        resource layer, which hands back the whole period - a day of
        midnight-to-midnight slots, which is no use to book against. Those
        fall back to ``_HOSPITAL_DEFAULT_DAY`` instead.

        :param str date_from: first day, 'YYYY-MM-DD' (inclusive)
        :param str date_to: last day, 'YYYY-MM-DD' (inclusive)
        :param int slot_minutes: slot length; defaults to half an hour
        :return: ``{employee_id: {'YYYY-MM-DD': [8.0, 8.5, ...]}}``, the
            times as float hours in the user's timezone - the same frame
            ``hospital.appointment.appointment_time`` is read and written in.
        """
        # The caller must be allowed to see these employees; the schedule
        # itself is then read as superuser, since an ordinary user cannot
        # read another person's time off (resource.calendar.leaves) and
        # would otherwise be offered slots the doctor is away for.
        self.check_access('read')
        slot = timedelta(minutes=slot_minutes or self._HOSPITAL_SLOT_MINUTES)
        tz = ZoneInfo(self.env.user.tz or 'UTC')
        start = datetime.combine(fields.Date.to_date(date_from), time.min, tzinfo=tz)
        end = datetime.combine(fields.Date.to_date(date_to), time.max, tzinfo=tz)
        day_from, day_to = self._HOSPITAL_DEFAULT_DAY

        employees = self.sudo()
        work_intervals, _dummy = employees.resource_id._get_valid_work_intervals(start, end)

        result = {}
        for employee in employees:
            per_day = defaultdict(list)
            # An employee with no calendar at all has no calendar to ask
            # (resource._is_fully_flexible would raise on the empty one).
            calendar = employee.resource_id.calendar_id
            flexible = not calendar or calendar._is_fully_flexible()
            for interval_start, interval_stop, _meta in work_intervals[employee.resource_id.id]:
                if not flexible:
                    self._hospital_slots_in(interval_start, interval_stop, slot, tz, per_day)
                    continue
                # No schedule: offer the default day on each day covered.
                first = interval_start.astimezone(tz)
                last = interval_stop.astimezone(tz)
                day = first.date()
                while day <= last.date():
                    self._hospital_slots_in(
                        max(first, datetime.combine(day, time(day_from), tzinfo=tz)),
                        min(last, datetime.combine(day, time(day_to), tzinfo=tz)),
                        slot, tz, per_day,
                    )
                    day += timedelta(days=1)
            result[employee.id] = {day: sorted(set(hours)) for day, hours in per_day.items()}
        return result

    def action_view_appointments(self):
        """Open appointments linked to this doctor."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Appointments'),
            'res_model': 'hospital.appointment',
            'views': [(False, 'list'), (False, 'form'), (False, 'calendar')],
            'domain': [('doctor_id', '=', self.id)],
            'context': {'default_doctor_id': self.id},
        }
