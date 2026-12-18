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

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError

from .hr_employee import DOCTOR_DOMAIN


class HospitalOpd(models.Model):
    """Represents a single outpatient (OPD) consultation between a patient
    and a doctor: vitals, diagnosis and treatment plan, plus the
    prescriptions, lab requests and invoices generated from that visit.
    """
    _name = 'hospital.opd'
    _description = 'Outpatient Department Consultation'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'hospital.invoice.mixin']
    _order = 'date desc, name desc'
    _check_company_auto = True
    _hospital_invoice_field = 'hospital_opd_id'
    _hospital_billing_type = 'opd'

    name = fields.Char(
        string='Consultation Ref',
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        index=True,
    )
    @api.model
    def _default_doctor_id(self):
        """Default to the current logged-in doctor if the user is a doctor."""
        if self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
            doc = self.env.user.employee_id
            if doc and doc.hospital_role == 'doctor':
                return doc.id
            doc = self.env['hr.employee'].search([
                ('user_id', '=', self.env.uid),
                ('hospital_role', '=', 'doctor'),
            ], limit=1)
            return doc.id if doc else False
        return False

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
        default=_default_doctor_id,
        required=True,
        tracking=True,
        check_company=True,
    )
    appointment_id = fields.Many2one(
        comodel_name='hospital.appointment',
        string='Appointment',
        check_company=True,
    )
    date = fields.Date(
        string='Consultation Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
        index=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('in_progress', 'In Progress'),
            ('done', 'Completed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        copy=False,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    # === CLINICAL === #
    chief_complaint = fields.Text(string='Chief Complaint')
    symptoms = fields.Text(string='Symptoms')
    diagnosis = fields.Text(string='Diagnosis', tracking=True)
    treatment_plan = fields.Text(string='Treatment Plan')
    follow_up_date = fields.Date(string='Follow-up Date')
    notes = fields.Text(string='Clinical Notes')

    # === VITALS === #
    temperature = fields.Float(string='Temperature (°C)', digits=(4, 1))
    blood_pressure_systolic = fields.Integer(string='BP Systolic (mmHg)')
    blood_pressure_diastolic = fields.Integer(string='BP Diastolic (mmHg)')
    pulse_rate = fields.Integer(string='Pulse Rate (bpm)')
    respiratory_rate = fields.Integer(string='Respiratory Rate')
    oxygen_saturation = fields.Float(string='SpO2 (%)', digits=(5, 2))
    weight = fields.Float(string='Weight (kg)', digits=(6, 2))
    height = fields.Float(string='Height (cm)', digits=(6, 2))
    bmi = fields.Float(
        string='BMI',
        compute='_compute_bmi',
        digits=(5, 2),
    )

    # === PRESCRIPTIONS & TESTS === #
    prescription_ids = fields.One2many(
        comodel_name='hospital.prescription',
        inverse_name='opd_id',
        string='Prescriptions',
    )
    lab_request_ids = fields.One2many(
        comodel_name='hospital.lab.request',
        inverse_name='opd_id',
        string='Lab Requests',
    )
    referral_ids = fields.One2many(
        comodel_name='hospital.patient.referral',
        inverse_name='source_opd_id',
        string='Referrals',
    )

    prescription_count = fields.Integer(
        compute='_compute_prescription_count',
        string='Total Prescriptions',
    )
    lab_request_count = fields.Integer(
        compute='_compute_lab_request_count',
        string='Total Lab Requests',
    )
    referral_count = fields.Integer(
        compute='_compute_referral_count',
        string='Total Referrals',
    )
    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='hospital_opd_id',
        string='Invoices',
        groups='account.group_account_invoice,account.group_account_readonly',
    )
    appointment_domain = fields.Json(compute='_compute_appointment_domain')
    is_assigned_doctor = fields.Boolean(
        compute='_compute_is_assigned_doctor',
        string="Is Current User Assigned Doctor",
    )

    def _compute_is_assigned_doctor(self):
        for rec in self:
            user = rec.env.user
            is_mgr = (
                user.has_group('medico_hospital_management.group_hospital_manager')
                or rec.env.is_admin()
            )
            rec.is_assigned_doctor = is_mgr or bool(rec.doctor_id and rec.doctor_id.user_id == user)

    @api.depends('patient_id', 'doctor_id')
    def _compute_appointment_domain(self):
        """Restrict selectable appointments to confirmed ones of the selected patient and doctor."""
        for rec in self:
            if rec.patient_id and rec.doctor_id:
                rec.appointment_domain = [
                    ('patient_id', '=', rec.patient_id.id),
                    ('doctor_id', '=', rec.doctor_id.id),
                    ('state', '=', 'confirmed'),
                ]
            else:
                rec.appointment_domain = [('id', 'in', [])]

    @api.onchange('patient_id', 'doctor_id')
    def _onchange_patient_doctor(self):
        """Clear the appointment when the patient or doctor changes."""
        self.appointment_id = False

    @api.onchange('doctor_id')
    def _onchange_doctor_id_warning(self):
        """Warn doctor users immediately in the form if they choose another doctor."""
        if self.doctor_id and not (self.env.su or self.env.is_admin() or self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            if self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
                if self.doctor_id.user_id != self.env.user:
                    current_doc = self.env.user.employee_id
                    if not current_doc or current_doc.hospital_role != 'doctor':
                        current_doc = self.env['hr.employee'].search([
                            ('user_id', '=', self.env.uid),
                            ('hospital_role', '=', 'doctor'),
                        ], limit=1)
                    return {
                        'warning': {
                            'title': _("Consulting Doctor Notice"),
                            'message': _(
                                "Doctors can only conduct consultations under their own profile (%(my_doctor)s). "
                                "You cannot record a consultation on behalf of %(other_doctor)s. "
                                "Please select yourself as the consulting doctor.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=self.doctor_id.name,
                            ),
                        }
                    }

    @api.depends('weight', 'height')
    def _compute_bmi(self):
        """BMI = weight(kg) / height(m)^2. Height is stored in centimeters,
        hence the conversion before squaring.
        """
        for rec in self:
            if rec.weight and rec.height:
                height_m = rec.height / 100
                rec.bmi = rec.weight / (height_m ** 2)
            else:
                rec.bmi = 0.0

    @api.depends('prescription_ids')
    def _compute_prescription_count(self):
        """Compute the total number of prescriptions linked to this consultation."""
        for rec in self:
            rec.prescription_count = len(rec.sudo().prescription_ids)

    @api.depends('lab_request_ids')
    def _compute_lab_request_count(self):
        """Compute the total number of lab requests linked to this consultation."""
        for rec in self:
            rec.lab_request_count = len(rec.sudo().lab_request_ids)

    @api.depends('referral_ids')
    def _compute_referral_count(self):
        """Compute the total number of referrals originating from this consultation."""
        for rec in self:
            rec.referral_count = len(rec.sudo().referral_ids)

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-assign sequence reference and validate doctor assignment."""
        if not (self.env.su or self.env.is_admin() or self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            if self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
                current_doc = self.env.user.employee_id
                if not current_doc or current_doc.hospital_role != 'doctor':
                    current_doc = self.env['hr.employee'].search([
                        ('user_id', '=', self.env.uid),
                        ('hospital_role', '=', 'doctor'),
                    ], limit=1)
                for vals in vals_list:
                    doctor_id = vals.get('doctor_id')
                    if doctor_id:
                        selected_doc = self.env['hr.employee'].browse(doctor_id)
                        if selected_doc.exists() and selected_doc.user_id != self.env.user:
                            raise UserError(_(
                                "Doctors can only conduct consultations under their own profile (%(my_doctor)s). "
                                "You cannot record a consultation on behalf of %(other_doctor)s. "
                                "Please select yourself as the consulting doctor, or have a Hospital Manager enter this record.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=selected_doc.name,
                            ))
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.opd'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        """Ensure doctors cannot reassign consultations to another doctor or edit other doctors' consultations."""
        if not (self.env.su or self.env.is_admin() or self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            if self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
                if 'doctor_id' in vals and vals['doctor_id']:
                    selected_doc = self.env['hr.employee'].browse(vals['doctor_id'])
                    if selected_doc.exists() and selected_doc.user_id != self.env.user:
                        raise UserError(_(
                            "Doctors cannot reassign consultations to another doctor (%(other_doctor)s). "
                            "Only Hospital Managers can reassign consultations between doctors.",
                            other_doctor=selected_doc.name,
                        ))
                for rec in self:
                    if rec.doctor_id.user_id and rec.doctor_id.user_id != self.env.user:
                        raise UserError(_(
                            "You cannot modify consultations belonging to %(other_doctor)s. "
                            "Doctors can only update their own consultation records.",
                            other_doctor=rec.doctor_id.name,
                        ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_in_progress_or_done(self) -> None:
        """Block deletion of a consultation once it has started or been
        completed, so the clinical record can't be lost; it must be
        cancelled instead.
        """
        blocked = self.filtered(lambda rec: rec.state in ('in_progress', 'done'))
        if blocked:
            state_labels = dict(self._fields['state'].selection)
            raise UserError(_(
                "You cannot delete OPD consultation '%(name)s' because "
                "it is %(state)s. Cancel it first.",
                name=blocked[0].name, state=state_labels[blocked[0].state],
            ))

    def action_start(self):
        """Start the OPD consultation."""
        self.filtered(lambda r: r.state == 'draft').write({'state': 'in_progress'})
        return True

    def action_done(self):
        """Complete the consultation and, if it originated from a booked
        appointment, mark that appointment as done too so the two records
        stay in sync.
        """
        self.filtered(lambda r: r.state == 'in_progress').write({'state': 'done'})
        if self.appointment_id:
            self.appointment_id.action_done()
        return True

    def action_cancel(self):
        """Cancel the OPD consultation."""
        self.filtered(
            lambda r: r.state not in ('done', 'cancelled')
        ).write({'state': 'cancelled'})
        return True

    # === CONSULTATION WINDOW === #
    # Fields the Consultation client action may write on the visit itself;
    # anything else in the payload is ignored.
    _CONSULTATION_FIELDS = (
        'chief_complaint', 'symptoms', 'diagnosis', 'treatment_plan', 'follow_up_date', 'notes',
        'temperature', 'blood_pressure_systolic', 'blood_pressure_diastolic', 'pulse_rate',
        'respiratory_rate', 'oxygen_saturation', 'weight', 'height',
    )
    _CONSULTATION_LINE_FIELDS = (
        'product_id', 'quantity', 'dosage', 'frequency', 'duration_days', 'route', 'instructions',
    )

    def _consultation_draft_prescription(self):
        """The prescription the Consultation window edits: this visit's first
        draft one. Confirmed/dispensed prescriptions are never touched."""
        self.ensure_one()
        return self.prescription_ids.filtered(lambda rx: rx.state == 'draft')[:1]

    def get_consultation_data(self) -> dict:
        """Everything the Consultation window needs to resume this visit."""
        self.ensure_one()
        prescription = self._consultation_draft_prescription()
        return {
            'id': self.id,
            'name': self.name,
            'state': self.state,
            'patient_id': self.patient_id.id,
            'doctor_id': self.doctor_id.id,
            'appointment_id': self.appointment_id.id,
            'values': {fname: self[fname] for fname in self._CONSULTATION_FIELDS},
            'prescription_id': prescription.id,
            'prescription_notes': prescription.notes or '',
            'referral_count': self.referral_count,
            'lines': [{
                'product_id': line.product_id.id,
                'product_name': line.product_id.display_name,
                **{fname: line[fname] for fname in self._CONSULTATION_LINE_FIELDS if fname != 'product_id'},
            } for line in prescription.line_ids.sorted('sequence')],
        }

    @api.model
    def save_consultation(self, payload: dict, complete: bool = False) -> dict:
        """Create or update a consultation from the Consultation window.

        The visit, its draft prescription and the medicine lines are written
        in one call so a failure never leaves half a consultation behind.
        With ``complete``, the visit is completed and the prescription (when
        it has medicines) confirmed, exactly as the form buttons would.
        """
        vals = {fname: payload[fname] for fname in self._CONSULTATION_FIELDS if fname in payload}
        if payload.get('id'):
            opd = self.browse(payload['id'])
            if opd.state in ('done', 'cancelled'):
                raise UserError(_("Consultation %s is already closed and can no longer be edited.", opd.name))
            opd.write(vals)
            opd.action_start()
        else:
            appointment = self.env['hospital.appointment'].browse(payload.get('appointment_id') or [])
            opd = self.create({
                **vals,
                'patient_id': payload['patient_id'],
                'doctor_id': payload['doctor_id'],
                'appointment_id': appointment.id,
                'state': 'in_progress',
            })
            if appointment:
                if not vals.get('chief_complaint') and appointment.chief_complaint:
                    opd.chief_complaint = appointment.chief_complaint
                appointment.write({'opd_id': opd.id, 'state': 'in_progress'})

        prescription = opd._consultation_draft_prescription()
        lines = [
            {fname: line[fname] for fname in self._CONSULTATION_LINE_FIELDS if fname in line}
            for line in payload.get('lines') or [] if line.get('product_id')
        ]
        if lines or payload.get('prescription_notes') or prescription:
            if not prescription:
                prescription = self.env['hospital.prescription'].create({
                    'patient_id': opd.patient_id.id,
                    'doctor_id': opd.doctor_id.id,
                    'opd_id': opd.id,
                    'date': opd.date,
                    'company_id': opd.company_id.id,
                })
            prescription.write({
                'notes': payload.get('prescription_notes') or False,
                'line_ids': [Command.clear()] + [
                    Command.create({**line, 'sequence': seq}) for seq, line in enumerate(lines, start=1)
                ],
            })
            if not lines and not prescription.notes:
                # Every medicine was removed again. Doctors may not delete
                # prescriptions, so the now-empty draft is cancelled instead.
                prescription.action_cancel()
                prescription = self.env['hospital.prescription']

        if complete:
            opd.action_done()
            if prescription.line_ids:
                prescription.action_confirm()
        return {
            'id': opd.id,
            'name': opd.name,
            'state': opd.state,
            'prescription_id': prescription.id,
            'prescription_name': prescription.name or False,
            'prescription_state': prescription.state or False,
        }

    def action_open_consultation(self):
        """Open this visit in the Consultation window."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'medico_hospital_management.Consultation',
            'name': _('Consultation'),
            'params': {'opd_id': self.id},
        }

    def action_create_prescription(self):
        """Create a new prescription linked to this consultation (patient,
        doctor and date carried over) and open it directly for editing.
        """
        self.ensure_one()
        prescription = self.env['hospital.prescription'].create({
            'patient_id': self.patient_id.id,
            'doctor_id': self.doctor_id.id,
            'opd_id': self.id,
            'date': self.date,
            'company_id': self.company_id.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prescription'),
            'res_model': 'hospital.prescription',
            'res_id': prescription.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    def action_view_prescriptions(self):
        """Open prescriptions linked to this OPD consultation."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prescriptions'),
            'res_model': 'hospital.prescription',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('opd_id', '=', self.id)],
            'context': {
                'default_opd_id': self.id,
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
            },
        }

    def _hospital_prepare_invoice_lines(self) -> list[dict]:
        """Charge the doctor's consultation fee for this visit."""
        self.ensure_one()
        return [{
            'name': _("Consultation Fee - %s", self.doctor_id.name),
            'quantity': 1.0,
            'price_unit': self.doctor_id.consultation_fee,
        }]

    def _hospital_prepare_invoice_values(self) -> dict:
        """Include linked appointment on the generated invoice."""
        return {
            **super()._hospital_prepare_invoice_values(),
            'hospital_appointment_id': self.appointment_id.id,
        }

    def action_view_lab_requests(self):
        """Open lab requests linked to this OPD consultation."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Lab Requests'),
            'res_model': 'hospital.lab.request',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('opd_id', '=', self.id)],
            'context': {
                'default_opd_id': self.id,
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
            },
        }

    def action_refer_patient(self):
        """Open modal to refer this patient to another department."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Refer Patient to Department'),
            'res_model': 'hospital.patient.referral',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_referring_doctor_id': self.doctor_id.id,
                'default_source_opd_id': self.id,
                'default_reason': self.diagnosis or self.treatment_plan or self.symptoms or '',
                'default_company_id': self.company_id.id,
            },
        }

    def action_view_referrals(self):
        """View referrals originating from this OPD consultation."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Referrals'),
            'res_model': 'hospital.patient.referral',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('source_opd_id', '=', self.id)],
            'context': {
                'default_patient_id': self.patient_id.id,
                'default_referring_doctor_id': self.doctor_id.id,
                'default_source_opd_id': self.id,
            },
        }
