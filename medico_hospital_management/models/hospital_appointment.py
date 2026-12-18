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


class HospitalAppointment(models.Model):
    """Represents a scheduled consultation between a patient and a doctor.

    Drives the OPD workflow: confirming and progressing an appointment can
    spawn a linked OPD visit (``opd_id``) and consultation invoices
    (``invoice_ids``) as the visit proceeds.
    """

    _name = 'hospital.appointment'
    _description = 'Hospital Appointment'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'hospital.invoice.mixin']
    _order = 'appointment_date desc, appointment_time desc'
    _check_company_auto = True
    _hospital_invoice_field = 'hospital_appointment_id'
    _hospital_billing_type = 'opd'

    name = fields.Char(
        string='Appointment Ref',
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
    doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Doctor',
        domain=DOCTOR_DOMAIN,
        required=True,
        tracking=True,
        check_company=True,
        index=True,
    )
    appointment_date = fields.Date(
        string='Appointment Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        index=True,
    )
    appointment_time = fields.Float(
        string='Time',
        required=True,
    )
    duration = fields.Float(
        string='Duration (hrs)',
        default=0.5,
    )
    appointment_type = fields.Selection(
        selection=[
            ('opd', 'OPD Consultation'),
            ('followup', 'Follow-up'),
            ('referral', 'Referral'),
            ('emergency', 'Emergency'),
            ('procedure', 'Procedure'),
        ],
        string='Type',
        default='opd',
        required=True,
    )
    referral_id = fields.Many2one(
        comodel_name='hospital.patient.referral',
        string='Referral',
        domain="[('patient_id', '=', patient_id), ('state', '=', 'pending')]",
        check_company=True,
        tracking=True,
        copy=False,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Scheduled'),
            ('confirmed', 'Confirmed'),
            ('in_progress', 'In Progress'),
            ('done', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    priority = fields.Selection(
        selection=[('0', 'Normal'), ('1', 'Urgent'), ('2', 'Emergency')],
        string='Priority',
        default='0',
    )
    chief_complaint = fields.Text(string='Chief Complaint')
    notes = fields.Text(string='Notes')

    opd_id = fields.Many2one(
        comodel_name='hospital.opd',
        string='OPD Record',
        readonly=True,
        copy=False,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    is_assigned_doctor = fields.Boolean(
        compute='_compute_is_assigned_doctor',
        string="Is Current User Assigned Doctor",
    )
    can_manage_appointment = fields.Boolean(
        compute='_compute_can_manage_appointment',
        string="Can Manage Appointment",
    )

    def _compute_is_assigned_doctor(self):
        for rec in self:
            user = rec.env.user
            is_mgr = user.has_group('medico_hospital_management.group_hospital_manager') or rec.env.is_admin()
            rec.is_assigned_doctor = is_mgr or bool(rec.doctor_id and rec.doctor_id.user_id == user)

    def _compute_can_manage_appointment(self):
        for rec in self:
            user = rec.env.user
            is_staff = (
                user.has_group('medico_hospital_management.group_hospital_manager') or
                user.has_group('medico_hospital_management.group_hospital_receptionist') or
                user.has_group('medico_hospital_management.group_hospital_nurse') or
                rec.env.is_admin()
            )
            rec.can_manage_appointment = is_staff or bool(rec.doctor_id and rec.doctor_id.user_id == user)

    patient_age = fields.Integer(
        related='patient_id.age',
        string='Age',
    )
    patient_gender = fields.Selection(
        related='patient_id.gender',
        string='Gender',
    )

    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='hospital_appointment_id',
        string='Invoices',
        groups='account.group_account_invoice,account.group_account_readonly',
    )

    @api.constrains('appointment_date')
    def _check_appointment_date(self) -> None:
        """Prevent scheduling new appointments in the past.

        Only applies while still in 'draft': confirmed/in-progress/done
        appointments are left untouched so historical or backdated records
        (e.g. imported data) don't get rejected retroactively.
        """
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.appointment_date < today and rec.state == 'draft':
                raise ValidationError(
                    _("Appointment date cannot be in the past.")
                )

    @api.constrains('patient_id', 'appointment_date', 'appointment_time')
    def _check_patient_appointment_conflict(self) -> None:
        """Prevent scheduling multiple active appointments for the same patient at the same date and time slot."""
        for rec in self:
            if rec.state == 'cancelled':
                continue
            if rec.patient_id and rec.appointment_date and rec.appointment_time is not False:
                rec_id = rec._origin.id if rec._origin else (rec.id if isinstance(rec.id, int) else False)
                domain = [
                    ('patient_id', '=', rec.patient_id.id),
                    ('appointment_date', '=', rec.appointment_date),
                    ('appointment_time', '=', rec.appointment_time),
                    ('state', '!=', 'cancelled'),
                ]
                if rec_id:
                    domain.append(('id', '!=', rec_id))
                if self.search_count(domain, limit=1):
                    raise ValidationError(_(
                        "This patient already has an appointment for the selected time slot."
                    ))

    @api.onchange('referral_id')
    def _onchange_referral_id(self):
        """When a referral is selected on an appointment, link doctor, reason and priority."""
        if self.referral_id:
            if self.referral_id.doctor_id:
                self.doctor_id = self.referral_id.doctor_id
            if self.referral_id.reason and not self.chief_complaint:
                self.chief_complaint = self.referral_id.reason
            if self.referral_id.priority and self.priority == '0':
                self.priority = self.referral_id.priority
            if self.referral_id.specialization_id:
                return {
                    'domain': {
                        'doctor_id': [
                            ('hospital_role', '=', 'doctor'),
                            ('specialization_ids', 'in', [self.referral_id.specialization_id.id]),
                        ]
                    }
                }

    @api.model_create_multi
    def create(self, vals_list):
        """Assign a sequence-based appointment reference when not provided."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.appointment'
                ) or _('New')
        records = super().create(vals_list)
        for rec in records:
            if rec.referral_id and rec.referral_id.state == 'pending':
                rec.referral_id.sudo().write({
                    'state': 'booked',
                    'appointment_id': rec.id,
                })
        return records

    def write(self, vals):
        if not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or
                self.env.user.has_group('medico_hospital_management.group_hospital_receptionist') or
                self.env.user.has_group('medico_hospital_management.group_hospital_nurse') or
                self.env.is_admin()):
            for rec in self:
                if rec.doctor_id and rec.doctor_id.user_id != self.env.user:
                    raise UserError(_("You are only allowed to modify appointments assigned to you."))
        res = super().write(vals)
        if 'referral_id' in vals and vals['referral_id']:
            for rec in self:
                if rec.referral_id and rec.referral_id.state == 'pending':
                    rec.referral_id.sudo().write({
                        'state': 'booked',
                        'appointment_id': rec.id,
                    })
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_in_progress_or_done(self) -> None:
        """Block deletion of appointments that are already underway or finished.

        Cancelling is the correct way to void an in-progress or completed
        appointment, since it may already have a linked OPD visit or bill.
        """
        blocked = self.filtered(lambda rec: rec.state in ('in_progress', 'done'))
        if blocked:
            state_labels = dict(self._fields['state'].selection)
            raise UserError(_(
                "You cannot delete appointment '%(name)s' because it is "
                "%(state)s. Cancel it first.",
                name=blocked[0].name, state=state_labels[blocked[0].state],
            ))

    def action_confirm(self):
        """Confirm the scheduled appointment."""
        self.filtered(lambda r: r.state == 'draft').write({'state': 'confirmed'})
        return True

    def action_in_progress(self):
        """Move the confirmed appointment to in-progress status."""
        self.filtered(lambda r: r.state == 'confirmed').write({'state': 'in_progress'})
        return True

    def action_done(self):
        """Mark the appointment as completed and complete any linked referral."""
        self.filtered(lambda r: r.state == 'in_progress').write({'state': 'done'})
        for rec in self:
            if rec.referral_id and rec.referral_id.state in ('pending', 'booked'):
                rec.referral_id.sudo().write({'state': 'completed'})
        return True

    def action_cancel(self):
        """Cancel the appointment and revert any booked referral back to pending."""
        self.filtered(
            lambda r: r.state not in ('done', 'cancelled')
        ).write({'state': 'cancelled'})
        for rec in self:
            if rec.referral_id and rec.referral_id.state == 'booked':
                rec.referral_id.sudo().write({'state': 'pending', 'appointment_id': False})
        return True

    def action_create_opd(self):
        """Create the OPD visit for this appointment and move it to 'in_progress'.

        Carries over the patient, doctor, date, and chief complaint so the
        OPD record starts pre-filled, then opens it for the consultation.
        """
        self.ensure_one()
        opd = self.env['hospital.opd'].create({
            'patient_id': self.patient_id.id,
            'doctor_id': self.doctor_id.id,
            'appointment_id': self.id,
            'date': self.appointment_date,
            'chief_complaint': self.chief_complaint,
            'company_id': self.company_id.id,
        })
        self.write({'opd_id': opd.id, 'state': 'in_progress'})
        return {
            'type': 'ir.actions.act_window',
            'name': _('OPD Consultation'),
            'res_model': 'hospital.opd',
            'res_id': opd.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def _hospital_prepare_invoice_lines(self) -> list[dict]:
        """Charge the doctor's consultation fee so front-desk staff don't
        have to re-enter it manually."""
        self.ensure_one()
        return [{
            'name': _("Consultation Fee - %s", self.doctor_id.name),
            'quantity': 1.0,
            'price_unit': self.doctor_id.consultation_fee,
        }]

    def _hospital_prepare_invoice_values(self) -> dict:
        """Include linked OPD consultation on the generated invoice."""
        return {
            **super()._hospital_prepare_invoice_values(),
            'hospital_opd_id': self.opd_id.id,
        }
