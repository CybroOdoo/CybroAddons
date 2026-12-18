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
from odoo.exceptions import UserError

from .hr_employee import DOCTOR_DOMAIN


class HospitalLabTestType(models.Model):
    """Catalog entry for a laboratory test the hospital can perform.

    Defines the test's category, price and normal reference range, which
    ``hospital.lab.result`` uses to derive whether a recorded result is
    normal, low, high or critical.
    """

    _name = 'hospital.lab.test.type'
    _description = 'Laboratory Test Type'
    _order = 'name'

    name = fields.Char(string='Test Name', required=True, index='trigram')
    code = fields.Char(string='Code', index=True)
    category = fields.Selection(
        selection=[
            ('hematology', 'Hematology'),
            ('biochemistry', 'Biochemistry'),
            ('microbiology', 'Microbiology'),
            ('serology', 'Serology'),
            ('urine', 'Urine Analysis'),
            ('imaging', 'Imaging'),
            ('other', 'Other'),
        ],
        string='Category',
        default='biochemistry',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    currency_id = fields.Many2one(
        comodel_name='res.currency',
        related='company_id.currency_id',
    )
    reference_range = fields.Char(string='Normal Reference Range')
    unit = fields.Char(string='Unit')
    normal_low = fields.Float(string='Normal Low')
    normal_high = fields.Float(string='Normal High')
    price = fields.Monetary(
        string='Test Price',
        currency_field='currency_id',
    )
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    _code_uniq = models.Constraint(
        'unique(code)',
        'Test code must be unique!',
    )

    def action_archive(self):
        """Archive laboratory test types (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to archive laboratory test types."))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive laboratory test types (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to unarchive laboratory test types."))
        return super().action_unarchive()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_used_in_results(self) -> None:
        """Block deletion of a test type once it has recorded results.

        Prevents orphaning historical ``hospital.lab.result`` records that
        reference this test type for their name, unit and reference range.
        """
        if self.env['hospital.lab.result'].search_count(
            [('test_type_id', 'in', self.ids)], limit=1
        ):
            raise UserError(_(
                "You cannot delete a test type that has been used in lab "
                "results."
            ))


class HospitalLabRequest(models.Model):
    """A doctor's order for one or more lab tests on a patient.

    Tracks the request through collection, processing and result stages,
    links back to the originating OPD/IPD visit, and owns the individual
    ``hospital.lab.result`` lines as well as any customer invoices
    generated for the requested tests.
    """

    _name = 'hospital.lab.request'
    _description = 'Laboratory Test Request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'hospital.invoice.mixin']
    _order = 'date desc, name desc'
    _check_company_auto = True
    _hospital_invoice_field = 'hospital_lab_request_id'
    _hospital_billing_type = 'lab'

    name = fields.Char(
        string='Lab Request Ref',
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
        string='Requested By',
        domain=DOCTOR_DOMAIN,
        required=True,
        tracking=True,
        check_company=True,
    )
    opd_id = fields.Many2one(
        comodel_name='hospital.opd',
        string='OPD Consultation',
        check_company=True,
    )
    ipd_id = fields.Many2one(
        comodel_name='hospital.ipd',
        string='IPD Admission',
        check_company=True,
    )
    date = fields.Date(
        string='Request Date',
        default=fields.Date.context_today,
        required=True,
        index=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('requested', 'Requested'),
            ('sample_collected', 'Sample Collected'),
            ('in_progress', 'Processing'),
            ('done', 'Results Ready'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
        index=True,
    )
    priority = fields.Selection(
        selection=[('0', 'Normal'), ('1', 'Urgent'), ('2', 'STAT')],
        string='Priority',
        default='0',
    )
    test_type_ids = fields.Many2many(
        comodel_name='hospital.lab.test.type',
        string='Tests Requested',
    )
    test_ids = fields.One2many(
        comodel_name='hospital.lab.result',
        inverse_name='request_id',
        string='Test Results',
    )
    notes = fields.Text(string='Clinical Notes')
    sample_collected_at = fields.Datetime(string='Sample Collected At')
    result_date = fields.Date(string='Result Date')

    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='hospital_lab_request_id',
        string='Invoices',
        groups='account.group_account_invoice,account.group_account_readonly',
    )
    opd_domain = fields.Json(compute='_compute_opd_ipd_domains')
    ipd_domain = fields.Json(compute='_compute_opd_ipd_domains')

    @api.model
    def default_get(self, fields_list):
        """Auto-populate patient and doctor from default OPD consultation or IPD admission."""
        res = super().default_get(fields_list)
        if 'doctor_id' in fields_list and not res.get('doctor_id'):
            if res.get('opd_id'):
                opd = self.env['hospital.opd'].browse(res['opd_id'])
                if opd.exists() and opd.doctor_id:
                    res['doctor_id'] = opd.doctor_id.id
            elif res.get('ipd_id'):
                ipd = self.env['hospital.ipd'].browse(res['ipd_id'])
                if ipd.exists() and ipd.doctor_id:
                    res['doctor_id'] = ipd.doctor_id.id
            elif self.env.user.has_group('medico_hospital_management.group_hospital_doctor'):
                doctor = self.env.user.employee_id
                if not doctor or doctor.hospital_role != 'doctor':
                    doctor = self.env['hr.employee'].search([
                        ('user_id', '=', self.env.uid),
                        ('hospital_role', '=', 'doctor'),
                    ], limit=1)
                if doctor:
                    res['doctor_id'] = doctor.id
        if 'patient_id' in fields_list and not res.get('patient_id'):
            if res.get('opd_id'):
                opd = self.env['hospital.opd'].browse(res['opd_id'])
                if opd.exists() and opd.patient_id:
                    res['patient_id'] = opd.patient_id.id
            elif res.get('ipd_id'):
                ipd = self.env['hospital.ipd'].browse(res['ipd_id'])
                if ipd.exists() and ipd.patient_id:
                    res['patient_id'] = ipd.patient_id.id
        return res

    @api.depends('patient_id', 'doctor_id', 'opd_id', 'ipd_id')
    def _compute_opd_ipd_domains(self):
        """Restrict selectable visits to the selected patient's ongoing OPD
        consultations / current IPD admissions with the selected doctor."""
        for rec in self:
            if rec.patient_id and rec.doctor_id:
                opd_domain = [
                    ('patient_id', '=', rec.patient_id.id),
                    ('doctor_id', '=', rec.doctor_id.id),
                    ('state', '=', 'in_progress'),
                ]
                ipd_domain = [
                    ('patient_id', '=', rec.patient_id.id),
                    ('doctor_id', '=', rec.doctor_id.id),
                    ('state', '=', 'admitted'),
                ]
                if rec.opd_id and rec.opd_id.state != 'in_progress':
                    opd_domain = ['|', ('id', '=', rec.opd_id.id)] + opd_domain
                if rec.ipd_id and rec.ipd_id.state != 'admitted':
                    ipd_domain = ['|', ('id', '=', rec.ipd_id.id)] + ipd_domain
                rec.opd_domain = opd_domain
                rec.ipd_domain = ipd_domain
            elif rec.opd_id or rec.ipd_id:
                rec.opd_domain = [('id', '=', rec.opd_id.id)] if rec.opd_id else [('id', 'in', [])]
                rec.ipd_domain = [('id', '=', rec.ipd_id.id)] if rec.ipd_id else [('id', 'in', [])]
            else:
                rec.opd_domain = [('id', 'in', [])]
                rec.ipd_domain = [('id', 'in', [])]

    @api.onchange('patient_id', 'doctor_id')
    def _onchange_patient_doctor(self):
        """Clear the OPD and IPD fields when the patient or doctor changes to a mismatch."""
        if self.opd_id:
            if self.patient_id and self.opd_id.patient_id != self.patient_id:
                self.opd_id = False
            elif self.doctor_id and self.opd_id.doctor_id and self.opd_id.doctor_id != self.doctor_id:
                self.opd_id = False
        if self.ipd_id:
            if self.patient_id and self.ipd_id.patient_id != self.patient_id:
                self.ipd_id = False
            elif self.doctor_id and self.ipd_id.doctor_id and self.ipd_id.doctor_id != self.doctor_id:
                self.ipd_id = False

    @api.onchange('opd_id')
    def _onchange_opd_id(self):
        """Auto-fill patient and doctor when an OPD consultation is selected."""
        if self.opd_id:
            if not self.patient_id and self.opd_id.patient_id:
                self.patient_id = self.opd_id.patient_id
            if not self.doctor_id and self.opd_id.doctor_id:
                self.doctor_id = self.opd_id.doctor_id

    @api.onchange('ipd_id')
    def _onchange_ipd_id(self):
        """Auto-fill patient and doctor when an IPD admission is selected."""
        if self.ipd_id:
            if not self.patient_id and self.ipd_id.patient_id:
                self.patient_id = self.ipd_id.patient_id
            if not self.doctor_id and self.ipd_id.doctor_id:
                self.doctor_id = self.ipd_id.doctor_id

    @api.model_create_multi
    def create(self, vals_list):
        """Assign a sequence-generated reference when none is supplied, and validate doctor assignment."""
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
                                "Doctors can only create lab requests under their own profile (%(my_doctor)s). "
                                "You cannot request lab tests on behalf of %(other_doctor)s.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=selected_doc.name,
                            ))
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.lab.request'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        """Ensure doctors cannot reassign lab requests to another doctor."""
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
                        "Doctors can only manage lab requests under their own profile (%(my_doctor)s). "
                        "You cannot reassign lab requests to %(other_doctor)s.",
                        my_doctor=current_doc.name if current_doc else self.env.user.name,
                        other_doctor=selected_doc.name,
                    ))
        return super().write(vals)

    def action_request(self):
        """Move draft lab requests to 'requested' status."""
        for rec in self.filtered(lambda r: r.state == 'draft'):
            if not rec.test_type_ids and not rec.test_ids:
                raise UserError(_("Add at least one test before submitting request."))
            rec.write({'state': 'requested'})
        return True

    def _check_lab_technician(self):
        """Ensure only laboratory technicians and managers can process lab samples and results."""
        if not (self.env.user.has_group('medico_hospital_management.group_hospital_lab_technician') or
                self.env.user.has_group('medico_hospital_management.group_hospital_manager') or
                self.env.is_superuser()):
            raise UserError(_("Only laboratory technicians and managers can process lab samples and results."))

    def action_collect_sample(self):
        """Move requested requests to 'sample_collected', stamping the time.

        Populates test result lines (test_ids) from selected test_type_ids
        if present. Requires at least one test before sample collection.
        """
        self._check_lab_technician()
        for rec in self.filtered(lambda r: r.state in ('draft', 'requested')):
            if rec.test_type_ids:
                existing_type_ids = rec.test_ids.mapped('test_type_id').ids
                new_results = []
                for test_type in rec.test_type_ids:
                    if test_type.id not in existing_type_ids:
                        new_results.append((0, 0, {
                            'test_type_id': test_type.id,
                        }))
                if new_results:
                    rec.write({'test_ids': new_results})

            if not rec.test_ids:
                raise UserError(_("Add at least one test before collecting sample."))
            rec.write({
                'state': 'sample_collected',
                'sample_collected_at': fields.Datetime.now(),
            })
        return True

    def action_start_processing(self):
        """Move sample-collected requests to in-progress status."""
        self._check_lab_technician()
        self.filtered(lambda r: r.state == 'sample_collected').write({'state': 'in_progress'})
        return True

    def action_done(self):
        """Mark processing lab requests as completed and record result date."""
        self._check_lab_technician()
        for rec in self.filtered(lambda r: r.state == 'in_progress'):
            rec.write({
                'state': 'done',
                'result_date': fields.Date.context_today(rec),
            })
        return True

    def action_cancel(self):
        """Cancel pending lab requests."""
        self.filtered(
            lambda r: r.state not in ('done', 'cancelled')
        ).write({'state': 'cancelled'})
        return True

    def _hospital_prepare_invoice_lines(self) -> list[dict]:
        """One line per test result, priced from the test type's price."""
        self.ensure_one()
        return [{
            'name': result.test_type_id.name,
            'quantity': 1.0,
            'price_unit': result.test_type_id.price,
        } for result in self.test_ids]

    def _hospital_prepare_invoice_values(self) -> dict:
        """Include linked OPD consultation and IPD admission on the generated invoice."""
        return {
            **super()._hospital_prepare_invoice_values(),
            'hospital_opd_id': self.opd_id.id,
            'hospital_ipd_id': self.ipd_id.id,
        }

    @api.ondelete(at_uninstall=False)
    def _unlink_except_not_draft(self) -> None:
        """Only allow deleting requests still in draft or cancelled.

        Once sample collection or processing has started, the request
        must be cancelled first rather than deleted outright.
        """
        blocked = self.filtered(lambda rec: rec.state not in ('draft', 'cancelled'))
        if blocked:
            state_labels = dict(self._fields['state'].selection)
            raise UserError(_(
                "You cannot delete lab request '%(name)s' because it is "
                "%(state)s. Cancel it first.",
                name=blocked[0].name, state=state_labels[blocked[0].state],
            ))


class HospitalLabResult(models.Model):
    """A single test's outcome within a ``hospital.lab.request``.

    Stores the raw result and derives a clinical status (normal/low/
    high/critical) by comparing the numeric value against the test
    type's normal range.
    """

    _name = 'hospital.lab.result'
    _description = 'Laboratory Test Result'
    _order = 'date desc, id desc'
    _rec_names_search = ['test_type_id', 'request_id']

    request_id = fields.Many2one(
        comodel_name='hospital.lab.request',
        string='Lab Request',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        related='request_id.company_id',
        store=True,
        readonly=True,
    )
    patient_id = fields.Many2one(
        comodel_name='hospital.patient',
        related='request_id.patient_id',
        string='Patient',
        store=True,
        readonly=True,
        index=True,
    )
    doctor_id = fields.Many2one(
        comodel_name='hr.employee',
        related='request_id.doctor_id',
        string='Requested By',
        store=True,
        readonly=True,
        index=True,
    )
    date = fields.Date(
        related='request_id.date',
        string='Request Date',
        store=True,
        readonly=True,
    )
    request_state = fields.Selection(
        related='request_id.state',
        string='Request Status',
        store=True,
        readonly=True,
        index=True,
    )
    test_type_id = fields.Many2one(
        comodel_name='hospital.lab.test.type',
        string='Test',
        required=True,
    )
    result_value = fields.Char(string='Result Value')
    result_numeric = fields.Float(string='Numeric Value', digits=(10, 4))
    unit = fields.Char(
        related='test_type_id.unit',
        string='Unit',
    )
    reference_range = fields.Char(
        related='test_type_id.reference_range',
        string='Reference Range',
    )
    result_status = fields.Selection(
        selection=[
            ('normal', 'Normal'),
            ('low', 'Below Normal'),
            ('high', 'Above Normal'),
            ('critical', 'Critical'),
        ],
        string='Status',
        compute='_compute_result_status',
        store=True,
    )
    notes = fields.Text(string='Notes')
    sequence = fields.Integer(default=10)

    @api.depends('request_id.name', 'test_type_id.name')
    def _compute_display_name(self):
        for rec in self:
            test_name = rec.test_type_id.name or _("Lab Result")
            req = rec.sudo().request_id
            if req and req.name:
                rec.display_name = f"{req.name} - {test_name}"
            else:
                rec.display_name = test_name

    def action_open_request(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.request_id.name,
            'res_model': 'hospital.lab.request',
            'res_id': self.request_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    @api.depends('result_numeric', 'test_type_id')
    def _compute_result_status(self):
        """Classify the numeric result against the test type's normal range.

        A value beyond the normal bound is flagged 'low'/'high'; a value
        that overshoots the bound by more than 20% is escalated to
        'critical' so severely abnormal results stand out to clinicians.
        """
        for rec in self:
            if not rec.result_numeric or not rec.test_type_id:
                rec.result_status = 'normal'
                continue
            low = rec.test_type_id.normal_low
            high = rec.test_type_id.normal_high
            val = rec.result_numeric
            # 20% past the normal bound is treated as clinically critical,
            # not just "out of range".
            if low and val < low * 0.8:
                rec.result_status = 'critical'
            elif low and val < low:
                rec.result_status = 'low'
            elif high and val > high * 1.2:
                rec.result_status = 'critical'
            elif high and val > high:
                rec.result_status = 'high'
            else:
                rec.result_status = 'normal'

    @api.ondelete(at_uninstall=False)
    def _unlink_except_request_done(self) -> None:
        """Prevent deleting a result once its parent request is finalized.

        Results are part of the permanent medical record once the lab
        request reaches 'done'.
        """
        blocked = self.filtered(lambda result: result.request_id.state == 'done')
        if blocked:
            raise UserError(_(
                "You cannot delete a result from lab request "
                "'%(name)s' because results are already finalized.",
                name=blocked[0].request_id.name,
            ))
