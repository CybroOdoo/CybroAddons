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

from odoo import api, fields, models, Command, _
from odoo.exceptions import AccessError, UserError

from .hr_employee import DOCTOR_DOMAIN


class HospitalPrescription(models.Model):
    """A doctor's prescription of medicines for a patient.

    Progresses through draft, confirmed, dispensed and cancelled states,
    links to the originating OPD/IPD visit, and owns its
    ``hospital.prescription.line`` items and any customer invoices
    created to charge for the medicines.
    """

    _name = 'hospital.prescription'
    _description = 'Medical Prescription'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'hospital.invoice.mixin']
    _order = 'date desc, name desc'
    _check_company_auto = True
    _hospital_invoice_field = 'hospital_prescription_id'
    _hospital_billing_type = 'pharmacy'

    name = fields.Char(
        string='Prescription Ref',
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
        string='Prescribed By',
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
        string='Prescription Date',
        default=fields.Date.context_today,
        required=True,
        index=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('dispensed', 'Dispensed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        tracking=True,
        copy=False,
    )
    line_ids = fields.One2many(
        comodel_name='hospital.prescription.line',
        inverse_name='prescription_id',
        string='Medicines',
    )
    notes = fields.Text(string='Instructions')
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )
    invoice_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='hospital_prescription_id',
        string='Invoices',
        groups='account.group_account_invoice,account.group_account_readonly',
    )
    picking_ids = fields.One2many(
        comodel_name='stock.picking',
        inverse_name='hospital_prescription_id',
        string='Deliveries',
        groups='stock.group_stock_user,medico_hospital_management.group_hospital_pharmacist,medico_hospital_management.group_hospital_manager',
    )
    delivery_count = fields.Integer(
        string='Delivery Count',
        compute='_compute_delivery_count',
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
                                "Doctors can only issue prescriptions under their own profile (%(my_doctor)s). "
                                "You cannot prescribe medicines on behalf of %(other_doctor)s.",
                                my_doctor=current_doc.name if current_doc else self.env.user.name,
                                other_doctor=selected_doc.name,
                            ))
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hospital.prescription'
                ) or _('New')
        return super().create(vals_list)

    def write(self, vals):
        """Ensure doctors cannot reassign prescriptions to another doctor."""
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
                        "Doctors can only manage prescriptions under their own profile (%(my_doctor)s). "
                        "You cannot reassign prescriptions to %(other_doctor)s.",
                        my_doctor=current_doc.name if current_doc else self.env.user.name,
                        other_doctor=selected_doc.name,
                    ))
        return super().write(vals)

    def action_confirm(self):
        """Confirm draft prescriptions that have at least one medicine line.

        A prescription with no lines has nothing to dispense or bill, so
        confirmation is blocked until one is added.
        """
        if not self.env.su:
            if not (self.env.user.has_group('medico_hospital_management.group_hospital_doctor') or
                    self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
                raise AccessError(_("Only doctors and managers can confirm prescriptions."))
        for rec in self.filtered(lambda r: r.state == 'draft'):
            if not rec.line_ids:
                raise UserError(_("Add at least one medicine to confirm the prescription."))
            rec.state = 'confirmed'
        return True

    @api.depends('picking_ids')
    def _compute_delivery_count(self):
        for rec in self:
            rec.delivery_count = len(rec.picking_ids)

    def action_view_deliveries(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("stock.action_picking_tree_all")
        if len(self.picking_ids) > 1:
            action['domain'] = [('id', 'in', self.picking_ids.ids)]
        elif self.picking_ids:
            form_view = [(self.env.ref('stock.view_picking_form').id, 'form')]
            if 'views' in action:
                action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
            else:
                action['views'] = form_view
            action['res_id'] = self.picking_ids.id
        action['context'] = dict(self.env.context, default_origin=self.name)
        return action

    def _create_dispense_picking(self):
        """Create and validate a stock delivery order (stock.picking) for the prescription's medicines."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.product_id and l.quantity > 0)
        if not lines:
            raise UserError(_(
                "Cannot dispense prescription '%(name)s' because there are no valid medicine lines with quantity greater than zero.",
                name=self.name,
            ))

        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1)
        picking_type = warehouse.out_type_id
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([
                ('code', '=', 'outgoing'),
                ('company_id', '=', self.company_id.id),
            ], limit=1)
        if not picking_type:
            picking_type = self.env['stock.picking.type'].search([
                ('code', '=', 'outgoing'),
            ], limit=1)
        if not picking_type:
            raise UserError(_(
                "No outgoing delivery operation type found for company '%(company)s'. Please configure a warehouse.",
                company=self.company_id.name,
            ))

        partner = self.patient_id.partner_id
        if not partner:
            partner = self.env['res.partner'].sudo().create({
                'name': self.patient_id.name,
                'email': self.patient_id.email,
                'phone': self.patient_id.phone,
                'company_id': self.company_id.id,
            })
            self.patient_id.partner_id = partner

        src_location = picking_type.default_location_src_id or self.env.ref('stock.stock_location_stock', raise_if_not_found=False)
        dest_location = partner.property_stock_customer or self.env['stock.location'].search([
            ('usage', '=', 'customer'),
            '|', ('company_id', '=', self.company_id.id), ('company_id', '=', False),
        ], limit=1) or self.env.ref('stock.stock_location_customers', raise_if_not_found=False)

        picking_vals = {
            'picking_type_id': picking_type.id,
            'partner_id': partner.id,
            'origin': self.name,
            'location_id': src_location.id,
            'location_dest_id': dest_location.id,
            'company_id': self.company_id.id,
            'hospital_prescription_id': self.id,
            'move_ids': [
                Command.create({
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.quantity,
                    'uom_id': line.product_id.uom_id.id,
                    'location_id': src_location.id,
                    'location_dest_id': dest_location.id,
                    'company_id': self.company_id.id,
                    'description_picking': line.medicine_name or line.product_id.display_name,
                })
                for line in lines
            ],
        }

        picking = self.env['stock.picking'].sudo().create(picking_vals)
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.with_context(skip_sms=True, skip_sanity_check=True).button_validate()
        return picking

    def action_dispense(self):
        """Mark confirmed prescriptions as dispensed and generate delivery order for medicines."""
        if not self.env.su:
            if not (self.env.user.has_group('medico_hospital_management.group_hospital_pharmacist') or
                    self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
                raise AccessError(_("Only pharmacists and managers can dispense prescriptions."))
        confirmed = self.filtered(lambda r: r.state == 'confirmed')
        for rec in confirmed:
            if not rec.picking_ids:
                rec._create_dispense_picking()
            rec.state = 'dispensed'
        return True

    def action_cancel(self):
        """Cancel pending prescriptions."""
        if not self.env.su:
            if not (self.env.user.has_group('medico_hospital_management.group_hospital_doctor') or
                    self.env.user.has_group('medico_hospital_management.group_hospital_pharmacist') or
                    self.env.user.has_group('medico_hospital_management.group_hospital_manager')):
                raise AccessError(_("Only doctors, pharmacists, and managers can cancel prescriptions."))
        self.filtered(
            lambda r: r.state not in ('dispensed', 'cancelled')
        ).write({'state': 'cancelled'})
        return True

    def _hospital_prepare_invoice_lines(self) -> list[dict]:
        """One line per medicine, priced at the product's current list price."""
        self.ensure_one()
        return [{
            'name': line.medicine_name,
            'product_id': line.product_id.id,
            'quantity': line.quantity,
            'price_unit': line.product_id.lst_price,
        } for line in self.line_ids]

    def _hospital_prepare_invoice_values(self) -> dict:
        """Include linked OPD consultation and IPD admission on the generated invoice."""
        return {
            **super()._hospital_prepare_invoice_values(),
            'hospital_opd_id': self.opd_id.id,
            'hospital_ipd_id': self.ipd_id.id,
        }

    @api.ondelete(at_uninstall=False)
    def _unlink_except_confirmed_or_dispensed(self) -> None:
        """Block deletion once a prescription has been confirmed or dispensed.

        Cancel it first so the outcome is preserved in the record's
        history instead of being silently removed.
        """
        blocked = self.filtered(lambda rec: rec.state in ('confirmed', 'dispensed'))
        if blocked:
            state_labels = dict(self._fields['state'].selection)
            raise UserError(_(
                "You cannot delete prescription '%(name)s' because it "
                "is %(state)s. Cancel it first.",
                name=blocked[0].name, state=state_labels[blocked[0].state],
            ))


class HospitalPrescriptionLine(models.Model):
    """A single medicine entry within a ``hospital.prescription``.

    Captures the prescribed product, dosage, frequency and route, and
    becomes an invoice line when the prescription is invoiced.
    """

    _name = 'hospital.prescription.line'
    _description = 'Prescription Line'

    prescription_id = fields.Many2one(
        comodel_name='hospital.prescription',
        string='Prescription',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        related='prescription_id.company_id',
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Medicine',
        required=True,
        domain=[('type', '=', 'consu')],
    )
    medicine_name = fields.Char(
        related='product_id.name',
        string='Medicine Name',
    )
    quantity = fields.Float(
        string='Quantity',
        default=1.0,
        digits='Product Unit of Measure',
    )
    dosage = fields.Char(string='Dosage')
    frequency = fields.Selection(
        selection=[
            ('once', 'Once Daily'),
            ('twice', 'Twice Daily'),
            ('thrice', 'Three Times Daily'),
            ('four', 'Four Times Daily'),
            ('sos', 'SOS (As Needed)'),
            ('other', 'Other'),
        ],
        string='Frequency',
        default='once',
    )
    duration_days = fields.Integer(string='Duration (Days)')
    route = fields.Selection(
        selection=[
            ('oral', 'Oral'),
            ('iv', 'Intravenous'),
            ('im', 'Intramuscular'),
            ('sc', 'Subcutaneous'),
            ('topical', 'Topical'),
            ('inhaled', 'Inhaled'),
        ],
        string='Route',
        default='oral',
    )
    instructions = fields.Text(string='Special Instructions')
    sequence = fields.Integer(string='Sequence', default=10)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_prescription_not_draft(self) -> None:
        """Only allow removing a line while its prescription is still draft.

        Once confirmed, lines must stay intact to match what was actually
        prescribed (and later billed/dispensed).
        """
        blocked = self.filtered(lambda line: line.prescription_id.state != 'draft')
        if blocked:
            raise UserError(_(
                "You cannot delete a line from prescription "
                "'%(name)s' because it is no longer in draft.",
                name=blocked[0].prescription_id.name,
            ))
