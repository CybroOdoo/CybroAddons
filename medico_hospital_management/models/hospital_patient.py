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

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class HospitalPatient(models.Model):
    """Represents a hospital patient's demographic and medical profile.

    Acts as the central record linked to that patient's appointments,
    OPD visits, and IPD admissions (invoices and prescriptions are reached
    through those records).
    """

    _name = 'hospital.patient'
    _description = 'Hospital Patient'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'patient_ref desc'
    _check_company_auto = True

    # === IDENTIFICATION === #
    name = fields.Char(
        string='Patient Name',
        required=True,
        tracking=True,
        index='trigram',
    )
    patient_ref = fields.Char(
        string='Patient ID',
        copy=False,
        readonly=True,
        default=lambda self: _('New'),
        index=True,
    )
    active = fields.Boolean(default=True)
    image_1920 = fields.Image(
        string='Photo',
        max_width=1920,
        max_height=1920,
    )

    # === DEMOGRAPHICS === #
    date_of_birth = fields.Date(string='Date of Birth', tracking=True)
    age = fields.Integer(
        string='Age',
        compute='_compute_age',
        store=True,
    )
    gender = fields.Selection(
        selection=[
            ('male', 'Male'),
            ('female', 'Female'),
            ('other', 'Other'),
        ],
        string='Gender',
        required=True,
        tracking=True,
    )
    blood_group = fields.Selection(
        selection=[
            ('A+', 'A+'), ('A-', 'A-'),
            ('B+', 'B+'), ('B-', 'B-'),
            ('AB+', 'AB+'), ('AB-', 'AB-'),
            ('O+', 'O+'), ('O-', 'O-'),
        ],
        string='Blood Group',
    )
    marital_status = fields.Selection(
        selection=[
            ('single', 'Single'),
            ('married', 'Married'),
            ('divorced', 'Divorced'),
            ('widowed', 'Widowed'),
        ],
        string='Marital Status',
    )

    # === CONTACT === #
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Contact',
        check_company=True,
        ondelete='restrict',
    )
    phone = fields.Char(string='Phone', tracking=True)
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
    street = fields.Char(string='Street')
    city = fields.Char(string='City')
    state_id = fields.Many2one(
        comodel_name='res.country.state',
        string='State',
    )
    country_id = fields.Many2one(
        comodel_name='res.country',
        string='Country',
    )

    # === MEDICAL INFO === #
    note = fields.Text(string='Medical Notes')
    allergies = fields.Text(string='Known Allergies')
    chronic_diseases = fields.Text(string='Chronic Diseases')
    emergency_contact = fields.Char(string='Emergency Contact')
    emergency_phone = fields.Char(string='Emergency Phone')

    # === RELATIONS === #
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    appointment_ids = fields.One2many(
        comodel_name='hospital.appointment',
        inverse_name='patient_id',
        string='Appointments',
    )
    opd_ids = fields.One2many(
        comodel_name='hospital.opd',
        inverse_name='patient_id',
        string='OPD Visits',
    )
    ipd_ids = fields.One2many(
        comodel_name='hospital.ipd',
        inverse_name='patient_id',
        string='IPD Admissions',
    )
    referral_ids = fields.One2many(
        comodel_name='hospital.patient.referral',
        inverse_name='patient_id',
        string='Referrals & Transfers',
    )

    # === COMPUTED === #
    appointment_count = fields.Integer(
        compute='_compute_appointment_count',
        string='Total Appointments',
    )
    opd_count = fields.Integer(
        compute='_compute_opd_count',
        string='Total OPD Visits',
    )
    ipd_count = fields.Integer(
        compute='_compute_ipd_count',
        string='Total IPD Admissions',
    )
    referral_count = fields.Integer(
        compute='_compute_referral_count',
        string='Total Referrals',
    )
    pending_referral_count = fields.Integer(
        compute='_compute_referral_count',
        string='Pending Referrals',
    )

    @api.depends('date_of_birth')
    def _compute_age(self):
        """Calculate the patient's age in years from date of birth."""
        today = fields.Date.context_today(self)
        for rec in self:
            rec.age = relativedelta(today, rec.date_of_birth).years if rec.date_of_birth else 0

    @api.depends('appointment_ids')
    def _compute_appointment_count(self):
        """Compute the total number of appointments for this patient."""
        for rec in self:
            rec.appointment_count = len(rec.appointment_ids)

    @api.depends('opd_ids')
    def _compute_opd_count(self):
        """Compute the total number of OPD visits for this patient."""
        for rec in self:
            rec.opd_count = len(rec.opd_ids)

    @api.depends('ipd_ids')
    def _compute_ipd_count(self):
        """Compute the total number of IPD admissions for this patient."""
        for rec in self:
            rec.ipd_count = len(rec.ipd_ids)

    @api.depends('referral_ids', 'referral_ids.state')
    def _compute_referral_count(self):
        """Compute the total and pending referrals for this patient."""
        for rec in self:
            rec.referral_count = len(rec.referral_ids)
            rec.pending_referral_count = len(rec.referral_ids.filtered(lambda r: r.state == 'pending'))

    @api.constrains('date_of_birth')
    def _check_date_of_birth(self):
        """Reject a date of birth set in the future."""
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.date_of_birth and rec.date_of_birth > today:
                raise ValidationError(_("Date of birth cannot be in the future."))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_has_medical_records(self) -> None:
        """Block deletion of a patient that already has clinical history.

        Once a patient has appointments, visits, prescriptions, lab
        requests, or invoices, deleting them would orphan those records, so
        users must archive the patient instead.
        """
        blocking_models = [
            ('hospital.appointment', 'patient_id', _("appointments")),
            ('hospital.opd', 'patient_id', _("OPD visits")),
            ('hospital.ipd', 'patient_id', _("IPD admissions")),
            ('hospital.prescription', 'patient_id', _("prescriptions")),
            ('hospital.lab.request', 'patient_id', _("lab requests")),
            ('account.move', 'hospital_patient_id', _("invoices")),
        ]
        for model_name, field_name, label in blocking_models:
            # The guard must see every linked record, whatever the deleting
            # user's record rules, allowed companies or accounting rights.
            if self.env[model_name].sudo().search_count(
                [(field_name, 'in', self.ids)], limit=1
            ):
                raise UserError(_(
                    "You cannot delete a patient that has %(label)s. "
                    "Archive the patient instead.",
                    label=label,
                ))

    @api.model_create_multi
    def create(self, vals_list):
        """Assign a sequence-based patient ID and auto-create a linked partner.

        A ``res.partner`` is created automatically when one isn't supplied
        so every patient has a contact record for invoicing/communication
        without requiring the user to create it manually first.
        """
        for vals in vals_list:
            if vals.get('patient_ref', _('New')) == _('New'):
                vals['patient_ref'] = self.env['ir.sequence'].next_by_code(
                    'hospital.patient'
                ) or _('New')
            if not vals.get('partner_id'):
                partner = self.env['res.partner'].create({
                    'name': vals.get('name'),
                    'phone': vals.get('phone'),
                    'phone_mobile_search': vals.get('mobile'),
                    'email': vals.get('email'),
                })
                vals['partner_id'] = partner.id
        return super().create(vals_list)

    def action_view_appointments(self):
        """Open appointments linked to this patient."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Appointments'),
            'res_model': 'hospital.appointment',
            'views': [(False, 'list'), (False, 'form'), (False, 'calendar')],
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
        }

    def action_view_opd(self):
        """Open OPD consultations linked to this patient."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('OPD Visits'),
            'res_model': 'hospital.opd',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
        }

    def action_view_ipd(self):
        """Open IPD admissions linked to this patient."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('IPD Admissions'),
            'res_model': 'hospital.ipd',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
        }

    def action_view_referrals(self):
        """Open referrals and transfers for this patient."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Referrals / Transfers'),
            'res_model': 'hospital.patient.referral',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('patient_id', '=', self.id)],
            'context': {'default_patient_id': self.id},
        }

    def action_archive(self):
        """Archive patient records (managers and receptionists only)."""
        if not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or
                self.env.user.has_group('medico_hospital_management.group_hospital_receptionist')):
            raise UserError(_("Only hospital managers and receptionists are allowed to archive patient records."))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive patient records (managers and receptionists only)."""
        if not (self.env.user.has_group('medico_hospital_management.group_hospital_manager') or
                self.env.user.has_group('medico_hospital_management.group_hospital_receptionist')):
            raise UserError(_("Only hospital managers and receptionists are allowed to unarchive patient records."))
        return super().action_unarchive()
