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


class HospitalIpd(models.Model):
    """Represents a patient's inpatient (IPD) admission: the stay in a
    given ward/bed from admission to discharge, along with the
    prescriptions, lab requests and invoices generated during the stay.
    Admitting/discharging/cancelling here drives the linked
    ``hospital.bed``'s occupancy state.
    """
    _name = 'hospital.ipd'
    _description = 'Inpatient Department Admission'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'hospital.invoice.mixin']
    _order = 'admission_date desc, name desc'
    # The default calendar view looks for _date_name (then 'date',
    # 'date_start'); an admission is placed by when the patient came in.
    _date_name = 'admission_date'
    _check_company_auto = True
    _hospital_invoice_field = 'hospital_ipd_id'
    _hospital_billing_type = 'ipd'

    name = fields.Char(
        string='Admission Ref',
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

    doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Attending Doctor',
        domain=DOCTOR_DOMAIN,
        default=_default_doctor_id,
        required=True,
        tracking=True,
        check_company=True,
    )
    ward_id = fields.Many2one(
        comodel_name='hospital.ward',
        string='Ward',
        required=True,
        tracking=True,
        check_company=True,
    )
    bed_id = fields.Many2one(
        comodel_name='hospital.bed',
        string='Bed',
        required=True,
        tracking=True,
        domain="[('ward_id', '=', ward_id), ('state', 'in', ('available', 'reserved'))]",
    )
    admission_date = fields.Datetime(
        string='Admission Date',
        required=True,
        default=fields.Datetime.now,
        tracking=True,
        index=True,
    )
    discharge_date = fields.Datetime(
        string='Discharge Date',
        tracking=True,
    )
    expected_discharge = fields.Date(string='Expected Discharge')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('admitted', 'Admitted'),
            ('discharged', 'Discharged'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        copy=False,
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    # === CLINICAL === #
    admission_reason = fields.Text(string='Reason for Admission', required=True)
    diagnosis = fields.Text(string='Primary Diagnosis', tracking=True)
    secondary_diagnosis = fields.Text(string='Secondary Diagnosis')
    treatment_notes = fields.Text(string='Treatment Notes')
    discharge_summary = fields.Text(string='Discharge Summary')
    diet_type = fields.Selection(
        selection=[
            ('normal', 'Normal'),
            ('diabetic', 'Diabetic'),
            ('low_salt', 'Low Salt'),
            ('liquid', 'Liquid'),
            ('npo', 'NPO (Nothing by Mouth)'),
        ],
        string='Diet Type',
        default='normal',
    )

    # === RELATIONS === #
    prescription_ids = fields.One2many(
        comodel_name='hospital.prescription',
        inverse_name='ipd_id',
        string='Prescriptions',
    )
    lab_request_ids = fields.One2many(
        comodel_name='hospital.lab.request',
        inverse_name='ipd_id',
        string='Lab Requests',
    )
    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='hospital_ipd_id',
        string='Invoices',
        groups='account.group_account_invoice,account.group_account_readonly',
    )

    # === COMPUTED === #
    prescription_count = fields.Integer(
        compute='_compute_prescription_count',
        string='Prescription Count',
    )
    lab_request_count = fields.Integer(
        compute='_compute_lab_request_count',
        string='Lab Request Count',
    )
    days_admitted = fields.Integer(
        compute='_compute_days_admitted',
        string='Days Admitted',
    )

    def _compute_prescription_count(self):
        """Compute the total number of prescriptions linked to this admission."""
        for rec in self:
            rec.prescription_count = len(rec.prescription_ids)

    def _compute_lab_request_count(self):
        """Compute the total number of lab requests linked to this admission."""
        for rec in self:
            rec.lab_request_count = len(rec.lab_request_ids)

    @api.depends('admission_date', 'discharge_date')
    def _compute_days_admitted(self):
        """Length of stay in days: for a discharged patient this is the
        admission-to-discharge span; for one still admitted it's the
        running count up to now.
        """
        for rec in self:
            if rec.admission_date and rec.discharge_date:
                delta = rec.discharge_date - rec.admission_date
                rec.days_admitted = delta.days
            elif rec.admission_date:
                delta = fields.Datetime.now() - rec.admission_date
                rec.days_admitted = delta.days
            else:
                rec.days_admitted = 0

    @api.onchange('admission_date', 'expected_discharge')
    def _onchange_expected_discharge(self):
        """Ensure the expected discharge date is not earlier than the admission date."""
        if (
            self.expected_discharge and self.admission_date
            and self.expected_discharge < self.admission_date.date()
        ):
            raise ValidationError(
                _("Expected discharge date cannot be earlier than the admission date.")
            )

    @api.constrains('admission_date', 'discharge_date')
    def _check_dates(self):
        """Ensure the discharge date, if set, never precedes admission."""
        for rec in self:
            if rec.admission_date and rec.discharge_date:
                if rec.discharge_date < rec.admission_date:
                    raise ValidationError(
                        _("Discharge date cannot be before admission date.")
                    )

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
                            'title': _("Attending Doctor Restricted"),
                            'message': _(
                                "Doctors can only admit patients under their own care (%(my_doctor)s). "
                                "You cannot admit a patient under %(other_doctor)s.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=self.doctor_id.name,
                            ),
                        }
                    }

    @api.model_create_multi
    def create(self, vals_list):
        """Auto-assign a sequence-based reference number when one wasn't
        explicitly provided (i.e. still the default 'New' placeholder),
        and provide a friendly error message if a doctor tries to create
        an admission under another doctor.
        """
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
                                "Doctors can only create IPD admissions under their own care (%(my_doctor)s). "
                                "You cannot admit a patient under %(other_doctor)s.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=selected_doc.name,
                            ))
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.ipd'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        """Ensure doctors cannot reassign the attending doctor of an IPD admission to another doctor."""
        if 'doctor_id' in vals and not (self.env.su or self.env.is_admin() or self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
            if self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
                selected_doc = self.env['hr.employee'].browse(vals['doctor_id'])
                if selected_doc.exists() and selected_doc.user_id != self.env.user:
                    current_doc = self.env.user.employee_id
                    if not current_doc or current_doc.hospital_role != 'doctor':
                        current_doc = self.env['hr.employee'].search([
                            ('user_id', '=', self.env.uid),
                            ('hospital_role', '=', 'doctor'),
                        ], limit=1)
                    raise UserError(_(
                        "Doctors can only manage IPD admissions under their own care (%(my_doctor)s). "
                        "You cannot reassign the attending doctor to %(other_doctor)s.",
                        my_doctor=current_doc.name if current_doc else self.env.user.name,
                        other_doctor=selected_doc.name,
                    ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_admitted_or_discharged(self) -> None:
        """Block deletion once a patient has actually been admitted or
        discharged, since the admission is part of their medical record.
        """
        blocked = self.filtered(lambda rec: rec.state in ('admitted', 'discharged'))
        if blocked:
            state_labels = dict(self._fields['state'].selection)
            raise UserError(_(
                "You cannot delete IPD admission '%(name)s' because it "
                "is %(state)s. This is part of the patient's medical "
                "record.",
                name=blocked[0].name, state=state_labels[blocked[0].state],
            ))

    def action_admit(self):
        """Admit the patient: claim the selected bed (raises if it's no
        longer available, preventing two admissions from grabbing the
        same bed) and move the admission to 'admitted'.
        """
        for rec in self.filtered(lambda r: r.state == 'draft'):
            rec.bed_id._allocate_to_patient(rec.patient_id.id, rec.id)
            rec.state = 'admitted'
        return True

    def action_discharge(self):
        """Discharge the patient: requires a discharge summary first,
        frees the bed back to available, and stamps the discharge time.
        """
        for rec in self.filtered(lambda r: r.state == 'admitted'):
            if not rec.discharge_summary:
                raise UserError(
                    _("Please provide a discharge summary before discharging the patient.")
                )
            rec.bed_id._release()
            rec.write({
                'state': 'discharged',
                'discharge_date': fields.Datetime.now(),
            })
        return True

    def action_cancel(self):
        """Cancel the admission. If the patient had already been admitted,
        free the bed so it becomes available again.
        """
        for rec in self.filtered(lambda r: r.state in ('draft', 'admitted')):
            if rec.state == 'admitted':
                rec.bed_id._release()
            rec.state = 'cancelled'
        return True

    def action_view_prescriptions(self):
        """Open prescriptions linked to this IPD admission."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Prescriptions'),
            'res_model': 'hospital.prescription',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('ipd_id', '=', self.id)],
            'context': {
                'default_ipd_id': self.id,
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
            },
        }

    def action_view_lab_requests(self):
        """Open lab requests linked to this IPD admission."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Lab Requests'),
            'res_model': 'hospital.lab.request',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('ipd_id', '=', self.id)],
            'context': {
                'default_ipd_id': self.id,
                'default_patient_id': self.patient_id.id,
                'default_doctor_id': self.doctor_id.id,
            },
        }
