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

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from .hr_employee import DOCTOR_DOMAIN


class HospitalPatientReferral(models.Model):
    """Represents an inter-department patient referral or transfer.

    Created during an OPD consultation or patient assessment when a doctor
    identifies that a patient requires evaluation in another department or by
    another specialist.
    """

    _name = 'hospital.patient.referral'
    _description = 'Patient Referral / Department Transfer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'referral_date desc, id desc'
    _check_company_auto = True

    @api.model
    def _default_referring_doctor_id(self):
        return self.env['hr.employee'].search([
            ('user_id', '=', self.env.uid),
            ('hospital_role', '=', 'doctor'),
        ], limit=1)

    @api.model
    def _default_department_id(self):
        return self.env.ref('medico_hospital_management.dept_doctors', raise_if_not_found=False)

    name = fields.Char(
        string='Referral Ref',
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        index=True,
    )
    patient_id = fields.Many2one(
        comodel_name='hospital.patient',
        string='Patient',
        required=True,
        tracking=True,
        check_company=True,
        index=True,
    )
    referring_doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Referring Doctor',
        domain=DOCTOR_DOMAIN,
        required=True,
        default=_default_referring_doctor_id,
        tracking=True,
        check_company=True,
    )
    source_opd_id = fields.Many2one(
        comodel_name='hospital.opd',
        string='Source Consultation',
        check_company=True,
        index=True,
    )
    specialization_id = fields.Many2one(
        comodel_name='hospital.specialization',
        string='Target Specialization',
        required=True,
        tracking=True,
    )
    department_id = fields.Many2one(
        comodel_name='hr.department',
        string='Department',
        default=_default_department_id,
        tracking=True,
        check_company=True,
    )
    doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Target Doctor',
        domain=DOCTOR_DOMAIN,
        tracking=True,
        check_company=True,
        help="Optional specific doctor requested for this referral.",
    )
    referral_date = fields.Date(
        string='Referral Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        index=True,
    )
    priority = fields.Selection(
        selection=[
            ('0', 'Normal'),
            ('1', 'Urgent'),
            ('2', 'Emergency'),
        ],
        string='Priority',
        default='0',
        tracking=True,
    )
    reason = fields.Text(
        string='Reason / Clinical Summary',
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('pending', 'Pending Booking'),
            ('booked', 'Appointment Booked'),
            ('completed', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='pending',
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    appointment_id = fields.Many2one(
        comodel_name='hospital.appointment',
        string='Booked Appointment',
        readonly=True,
        copy=False,
        check_company=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    @api.onchange('specialization_id')
    def _onchange_specialization_id(self):
        """When target specialization changes, reset doctor if mismatched and auto-sync department."""
        if self.specialization_id and self.doctor_id:
            if self.specialization_id not in self.doctor_id.specialization_ids:
                self.doctor_id = False
        if not self.doctor_id:
            self.department_id = self._default_department_id()
        if self.specialization_id:
            return {
                'domain': {
                    'doctor_id': [
                        ('hospital_role', '=', 'doctor'),
                        ('specialization_ids', 'in', [self.specialization_id.id]),
                    ]
                }
            }
        return {
            'domain': {
                'doctor_id': DOCTOR_DOMAIN,
            }
        }

    @api.onchange('doctor_id')
    def _onchange_doctor_id(self):
        """When doctor is chosen, auto-sync target specialization and department."""
        if self.doctor_id:
            if self.doctor_id.specialization_ids:
                if not self.specialization_id or self.specialization_id not in self.doctor_id.specialization_ids:
                    self.specialization_id = self.doctor_id.specialization_ids[0]
            self.department_id = self.doctor_id.department_id or self._default_department_id()
        elif not self.department_id:
            self.department_id = self._default_department_id()

    @api.constrains('doctor_id', 'specialization_id')
    def _check_doctor_specialization(self):
        for rec in self:
            if rec.doctor_id and rec.specialization_id:
                if rec.specialization_id not in rec.doctor_id.specialization_ids:
                    raise ValidationError(_(
                        "Doctor %(doctor)s does not belong to target specialization '%(spec)s'.",
                        doctor=rec.doctor_id.display_name,
                        spec=rec.specialization_id.display_name,
                    ))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.user.has_group('medico_hospital_management.group_hospital_doctor') and not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or self.env.is_admin()):
            doctor_emp = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.uid), ('hospital_role', '=', 'doctor')], limit=1)
            for vals in vals_list:
                if doctor_emp:
                    if vals.get('referring_doctor_id') and vals['referring_doctor_id'] != doctor_emp.id:
                        other_doc = self.env['hr.employee'].sudo().browse(vals['referring_doctor_id'])
                        raise UserError(_(
                            "You can only author referrals on behalf of yourself (%(logged_doctor)s). "
                            "You cannot select %(other_doctor)s as the referring doctor. "
                            "Only Hospital Managers can create referrals on behalf of other doctors.",
                            logged_doctor=doctor_emp.name,
                            other_doctor=other_doc.name if other_doc.exists() else _('another doctor'),
                        ))
                    vals['referring_doctor_id'] = doctor_emp.id
        default_dept = self._default_department_id()
        for vals in vals_list:
            if vals.get('doctor_id'):
                doc = self.env['hr.employee'].sudo().browse(vals['doctor_id'])
                vals['department_id'] = doc.department_id.id if doc.department_id else (default_dept.id if default_dept else False)
            elif not vals.get('department_id') and default_dept:
                vals['department_id'] = default_dept.id
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.patient.referral'
                ) or _('New')
        records = super().create(vals_list)
        for rec in records:
            if rec.source_opd_id:
                rec.source_opd_id.message_post(
                    body=_(
                        "Referral %s created for specialization %s (Priority: %s).",
                        rec.name,
                        rec.specialization_id.display_name,
                        dict(rec._fields['priority'].selection).get(rec.priority, rec.priority),
                    )
                )
            if rec.patient_id:
                rec.patient_id.message_post(
                    body=_(
                        "Patient referred to %s by %s.",
                        rec.specialization_id.display_name,
                        rec.referring_doctor_id.display_name,
                    )
                )
        return records

    def write(self, vals):
        if not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or self.env.is_admin()):
            doctor_emp = self.env['hr.employee'].sudo().search([('user_id', '=', self.env.uid), ('hospital_role', '=', 'doctor')], limit=1)
            for rec in self:
                if rec.state != 'pending' and any(k not in ('state', 'appointment_id') for k in vals):
                    raise UserError(_("You cannot modify a referral that has already been booked or completed."))
                if doctor_emp and rec.referring_doctor_id != doctor_emp:
                    raise UserError(_("You are only allowed to modify referrals that you authored."))
                if 'referring_doctor_id' in vals and vals['referring_doctor_id'] != rec.referring_doctor_id.id:
                    raise UserError(_("The referring doctor cannot be changed once recorded."))
        if 'doctor_id' in vals:
            if vals.get('doctor_id'):
                doc = self.env['hr.employee'].sudo().browse(vals['doctor_id'])
                default_dept = self._default_department_id()
                vals['department_id'] = doc.department_id.id if doc.department_id else (default_dept.id if default_dept else False)
            elif 'department_id' not in vals:
                default_dept = self._default_department_id()
                vals['department_id'] = default_dept.id if default_dept else False
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_pending_and_manager(self):
        for rec in self:
            if rec.state in ('booked', 'completed'):
                raise UserError(_("You cannot delete referral '%s' because it is %s. Cancel it instead.") % (rec.name, rec.state))
            if not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or self.env.is_admin()):
                raise UserError(_("Only hospital managers can delete referral records."))

    def action_cancel(self):
        """Cancel the referral."""
        for rec in self:
            if rec.state == 'completed':
                raise UserError(_("Completed referrals cannot be cancelled."))
            if rec.appointment_id and rec.appointment_id.state not in ('cancelled', 'done'):
                rec.appointment_id.action_cancel()
        self.write({'state': 'cancelled'})
        return True

    def action_set_pending(self):
        """Reset a cancelled referral to pending."""
        self.filtered(lambda r: r.state == 'cancelled').write({'state': 'pending', 'appointment_id': False})
        return True
