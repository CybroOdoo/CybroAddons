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
"""Pharmaceutical customer registration, licensing, and approval workflow models."""
import base64
import re
import uuid
from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .res_company import EXPIRED_LICENSE_ACTIONS

try:
    from odoo.tools.binary import BinaryBytes
except ImportError:
    BinaryBytes = None


_POST_APPROVAL_LOCKED_FIELDS = frozenset({
    'customer_type',
    'license_scope_ids',
    'allowed_product_category_ids',
    'primary_license_no',
    'license_expiry_date',
    'pharmacy_license_no',
    'pharmacy_license_expiry',
    'pharmacy_license_file',
    'pharmacy_license_filename',
    'pharmacist_name',
    'pharmacist_reg_no',
    'pharmacist_cert_expiry',
    'pharmacist_cert_file',
    'pharmacist_cert_filename',
    'hospital_reg_no',
    'hospital_license_expiry',
    'hospital_license_file',
    'hospital_license_filename',
    'hospital_drug_permit_no',
    'hospital_drug_permit_expiry',
    'hospital_drug_permit_file',
    'hospital_drug_permit_filename',
    'wholesale_license_no',
    'wholesale_license_expiry',
    'wholesale_license_file',
    'wholesale_license_filename',
    'gdp_cert_no',
    'gdp_cert_expiry',
    'gdp_certificate_file',
    'gdp_certificate_filename',
    'mfg_license_no',
    'mfg_license_expiry',
    'mfg_license_file',
    'mfg_license_filename',
    'gmp_cert_no',
    'gmp_cert_expiry',
    'gmp_certificate_file',
    'gmp_certificate_filename',
    'research_license_no',
    'research_license_expiry',
    'research_license_file',
    'research_license_filename',
    'lab_accreditation_no',
    'lab_accreditation_expiry',
    'lab_accreditation_file',
    'lab_accreditation_filename',
    'other_license_no',
    'other_license_expiry',
    'other_license_file',
    'other_license_filename',
    'document_criterion_ids',
    'supporting_document_ids',
    'req_drug_license',
    'req_pharmacist_cert',
    'req_gdp_cert',
    'req_gmp_cert',
    'req_hospital_permit',
    'req_research_approval',
    'req_gst',
    'req_pan',
})


_LOCKED_MANDATORY_CRITERIA = frozenset({
    'Retail Pharmacy / Drug Sale Licence',
    'Pharmacist Registration Certificate',
})


CUSTOMER_TYPE_DOCUMENT_CRITERIA = {
    'pharmacy': [
        ('Business Registration Certificate', True),
        ('Tax Registration Certificate', True),
        ('Retail Pharmacy / Drug Sale Licence', True),
        ('Pharmacist Registration Certificate', True),
        ('Pharmacist Appointment Letter', True),
        ('Business Premises Address Proof', True),
        ('Controlled Drug Licence / Permit (if applicable)', False),
        ('Cold-Chain Storage Declaration (if applicable)', False),
    ],
    'hospital': [
        ('Hospital Registration Certificate', True),
        ('Healthcare Facility Operating Licence', True),
        ('Business Registration / Incorporation Certificate', True),
        ('Tax Registration Certificate', True),
        ('Hospital Premises Address Proof', True),
        ('Authorized Signatory Authorization Letter', True),
        ('Procurement Authorization Letter', True),
        ('Hospital Pharmacy / Drug Sale Licence (if applicable)', False),
        ('Controlled Drug Authorisation (if applicable)', False),
        ('Cold-Chain Storage Declaration (if applicable)', False),
    ],
    'wholesaler': [
        ('Business Registration Certificate', True),
        ('Tax Registration Certificate', True),
        ('Wholesale Pharmaceutical Distribution Licence', True),
        ('Good Distribution Practice (GDP) Certificate (if applicable)', False),
        ('Responsible Person Qualification Certificate', True),
        ('Responsible Person Appointment Letter', True),
        ('Warehouse / Premises Address Proof', True),
        ('Storage Facility Declaration', True),
        ('Controlled Drug Distribution Authorisation (if applicable)', False),
        ('Import / Export Authorisation (if applicable)', False),
    ],
    'manufacturer': [
        ('Business Registration / Incorporation Certificate', True),
        ('Tax Registration Certificate', True),
        ('Pharmaceutical Manufacturing Licence', True),
        ('Good Manufacturing Practice (GMP) Certificate', True),
        ('Manufacturing Facility Address Proof', True),
        ('Approved Product / Manufacturing Scope', True),
        ('Qualified Person / Responsible Person Certificate', True),
        ('Quality Assurance / Quality Control Details', True),
        ('Import / Export Authorisation (if applicable)', False),
        ('Controlled Substance Manufacturing Authorisation (if applicable)', False),
    ],
    'research': [
        ('Business Registration Certificate', True),
        ('Tax Registration Certificate', True),
        ('Laboratory / Diagnostic Establishment Registration Certificate', True),
        ('Laboratory Operating Licence', True),
        ('Laboratory Premises Address Proof', True),
        ('Laboratory Director Qualification Certificate', True),
        ('Professional Registration Certificate', True),
        ('NABL / ISO 15189 Accreditation Certificate (if applicable)', False),
        ('Research Ethics Committee Approval (if applicable)', False),
        ('Clinical Trial / Research Authorisation (if applicable)', False),
        ('Biomedical Waste Authorisation (if applicable)', False),
    ],
    'other': [
        ('Business Registration Certificate', True),
        ('Tax Registration Certificate', True),
        ('Healthcare Establishment Registration Certificate', True),
        ('Healthcare Facility Operating Licence', True),
        ('Facility Premises Address Proof', True),
        ('Responsible Medical Professional Qualification Certificate', True),
        ('Professional Registration Certificate', True),
        ('Pharmacy / Drug Sale Licence (if applicable)', False),
        ('Controlled Drug Authorisation (if applicable)', False),
        ('Storage Capability Declaration (if applicable)', False),
    ],
}


GST_NUMBER_REGEX = re.compile(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$')
PAN_NUMBER_REGEX = re.compile(r'^[A-Z]{5}[0-9]{4}[A-Z]{1}$')


class Customer(models.Model):
    """Customer Registration and License Management for Pharmaceutical ERP."""
    _name = 'customer'
    _description = 'Pharma Customer Registration and License Management'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin', 'pharma.ai.verification.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Customer Name',
        required=True,
        tracking=True,
        help='Name of the customer or healthcare entity.'
    )
    reference = fields.Char(
        string='Registration Reference',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: self.env._('New'),
        help='Unique sequential reference number for the registration.'
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Linked Partner',
        copy=False,
        readonly=True,
        tracking=True,
        help='Master partner record in Odoo linked upon approval.'
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        default=lambda self: self.env.company,
        index=True,
        tracking=True,
        help='Company managing this customer registration.'
    )
    customer_type = fields.Selection(
        selection=[
            ('pharmacy', 'Pharmacy / Retailer'),
            ('hospital', 'Hospital / Healthcare Institution'),
            ('wholesaler', 'Wholesaler / Distributor'),
            ('manufacturer', 'Pharmaceutical Manufacturer'),
            ('research', 'Clinical Research / Diagnostic Lab'),
            ('other', 'Other Healthcare Facility'),
        ],
        required=True,
        default='pharmacy',
        tracking=True,
        help='Category of pharmaceutical customer. The required license criteria and document uploads depend on this type.'
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('request_sent', 'Waiting for Customer Action'),
            ('documents_received', 'Approval Pending'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
        help='Workflow stage of customer registration and license qualification.'
    )
    email = fields.Char(
        required=True,
        tracking=True,
        help='Email address used to send license upload requests and approval confirmations.'
    )
    phone = fields.Char(tracking=True)
    mobile = fields.Char()
    street = fields.Char()
    street2 = fields.Char()
    city = fields.Char()
    state_id = fields.Many2one(comodel_name='res.country.state')
    zip = fields.Char(string='ZIP / Postal Code')
    country_id = fields.Many2one(comodel_name='res.country')
    website = fields.Char()
    active = fields.Boolean(default=True, help='Uncheck to archive this record.')
    is_blocked = fields.Boolean(
        string='Blocked',
        default=False,
        tracking=True,
        copy=False,
        help='If checked, this customer is blocked from appearing in Sale Orders and placing new orders.'
    )

    access_token = fields.Char(
        copy=False,
        readonly=True,
        help='Secure token used for customer portal document submission.'
    )
    submission_date = fields.Datetime(
        readonly=True,
        copy=False,
        help='Date and time when the customer submitted license documents via portal.'
    )
    approval_date = fields.Date(
        readonly=True,
        copy=False,
        help='Date when admin approved the customer.'
    )
    approved_by = fields.Many2one(
        comodel_name='res.users',
        readonly=True,
        copy=False,
        help='User who reviewed and approved the customer.'
    )
    rejection_reason = fields.Text(
        copy=False,
        help='Explanation provided if registration is rejected.'
    )
    internal_notes = fields.Text()

    renewal_of_id = fields.Many2one(
        comodel_name='customer',
        ondelete='set null',
        copy=False,
        index=True,
        help='Previous customer qualification record that this renewal is linked to.'
    )
    renewal_ids = fields.One2many(
        comodel_name='customer',
        inverse_name='renewal_of_id',
        string='Renewals',
        copy=False,
    )
    is_renewal = fields.Boolean(
        default=False,
        copy=False,
        index=True,
        help='Indicates whether this record is a license renewal qualification.'
    )
    renewal_count = fields.Integer(
        compute='_compute_renewal_count',
    )

    license_scope_ids = fields.Many2many(
        comodel_name='pharma.license.scope',
        relation='customer_pharma_license_scope_rel',
        column1='customer_id',
        column2='scope_id',
        string='Permitted License Scopes',
        tracking=True,
        help='Permitted statutory medicine license scopes (e.g. Schedule H, Schedule X, Cold Chain) authorized for this customer.'
    )
    allowed_product_category_ids = fields.Many2many(
        comodel_name='product.category',
        relation='customer_product_category_rel',
        column1='customer_id',
        column2='category_id',
        string='Permitted Product Categories',
        tracking=True,
        help='Specific product categories the customer is authorized to purchase. If configured, sales of products outside these categories will be blocked.'
    )
    question_ids = fields.One2many(
        comodel_name='customer.question',
        inverse_name='customer_id',
        string='Custom Qualification Questions',
        copy=True,
        help='Specific compliance questions requested for this customer to answer via the website portal form.'
    )

    @api.onchange('customer_type')
    def _onchange_customer_type_set_license_scopes(self):
        """Pre-populate recommended license scopes based on customer category."""
        if not self.customer_type:
            return
        Scope = self.env['pharma.license.scope']
        scope_codes = []
        if self.customer_type == 'pharmacy':
            scope_codes = ['general_otc', 'schedule_h']
        elif self.customer_type == 'hospital':
            scope_codes = ['general_otc', 'schedule_h', 'cold_chain', 'medical_device']
        elif self.customer_type == 'wholesaler':
            scope_codes = ['general_otc', 'schedule_h', 'medical_device']
        elif self.customer_type == 'manufacturer':
            scope_codes = ['general_otc', 'schedule_h', 'cold_chain', 'medical_device', 'schedule_x']
        elif self.customer_type == 'research':
            scope_codes = ['clinical_trial']

        if scope_codes and not self.license_scope_ids:
            scopes = Scope.search([('code', 'in', scope_codes)])
            if scopes:
                self.license_scope_ids = scopes

    def _clean_binary_vals(self, vals):
        if not BinaryBytes or not isinstance(vals, dict):
            return vals
        cleaned = dict(vals)
        for fname, val in list(cleaned.items()):
            if isinstance(val, bytes) and fname in self._fields and self._fields[fname].type == 'binary':
                try:
                    cleaned[fname] = BinaryBytes(base64.b64decode(val, validate=True))
                except ValueError:
                    cleaned[fname] = BinaryBytes(val)
        return cleaned

    def write(self, vals):
        """Clean binary values, enforce post-approval locks, and sync partner scopes/categories."""
        if not self.env.su and (_POST_APPROVAL_LOCKED_FIELDS & set(vals)):
            approved_recs = self.filtered(lambda r: r.state == 'approved')
            if approved_recs:
                raise ValidationError(self.env._(
                    "License details, expiry dates, and authorized scopes/categories cannot be modified after approval. "
                    "Please create a Renewal record to update them."
                ))
        vals = self._clean_binary_vals(vals)
        res = super().write(vals)
        if 'license_scope_ids' in vals or 'allowed_product_category_ids' in vals:
            for rec in self:
                if rec.partner_id:
                    rec.partner_id.write({
                        'license_scope_ids': [(6, 0, rec.license_scope_ids.ids)],
                        'allowed_product_category_ids': [(6, 0, rec.allowed_product_category_ids.ids)],
                    })
        return res

    # -------------------------------------------------------------------------
    # ADMIN REQUEST SELECTION: REQUIRED DOCUMENTS & QUESTIONS
    # -------------------------------------------------------------------------
    req_drug_license = fields.Boolean(
        string='Drug / Operating License',
        default=True,
        tracking=True,
        help='Check to request the primary drug / establishment license certificate and number from the customer.'
    )
    req_pharmacist_cert = fields.Boolean(
        string='Request Pharmacist Council Certificate',
        default=True,
        tracking=True,
        help='Check to request registered pharmacist name, registration number, and certificate.'
    )
    req_hospital_permit = fields.Boolean(
        string='Hospital Establishment & Drug Permit',
        default=False,
        tracking=True,
        help='Check to request hospital clinical establishment registration and drug dispensation permit.'
    )
    req_gdp_cert = fields.Boolean(
        string='Request GDP / Storage Compliance Certificate',
        default=False,
        tracking=True,
        help='Check to request Good Distribution Practice or cold-chain storage compliance certificate.'
    )
    req_gmp_cert = fields.Boolean(
        string='GMP / Manufacturing License',
        default=False,
        tracking=True,
        help='Check to request drug manufacturing license and GMP compliance certificate.'
    )
    req_research_approval = fields.Boolean(
        string='Research Approval & Lab Accreditation',
        default=False,
        tracking=True,
        help='Check to request clinical trial ethics approval and NABL / ISO lab accreditation.'
    )
    req_gst = fields.Boolean(
        string='GST Registration Certificate',
        default=False,
        tracking=True,
        help='Check to request GST number and registration certificate copy from the customer.'
    )
    req_pan = fields.Boolean(
        string='PAN Card Document',
        default=False,
        tracking=True,
        help='Check to request PAN card details and document copy from the customer.'
    )
    custom_question_notes = fields.Text(
        string='Questions / Specific Instructions for Customer',
        help='Enter any specific questions, requirements, or instructions for the customer to answer in the email and portal.'
    )
    document_criterion_ids = fields.One2many(
        comodel_name='customer.document.criterion',
        inverse_name='customer_id',
        string='Required License & Document Criteria',
        copy=False,
        help='Checklist of license and document criteria based on customer type.',
    )
    uploaded_document_criterion_ids = fields.One2many(
        comodel_name='customer.document.criterion',
        compute='_compute_uploaded_document_criterion_ids',
        string='Uploaded Documents',
    )

    @api.depends('document_criterion_ids.document_filename', 'document_criterion_ids.document_file')
    def _compute_uploaded_document_criterion_ids(self):
        for rec in self:
            rec.uploaded_document_criterion_ids = rec.document_criterion_ids.filtered(
                lambda c: bool(c.document_filename or c.document_file)
            )

    @api.model
    def _default_document_criteria_commands(self, customer_type, include_clear=True):
        """Build One2many commands for the document criteria of the given customer type."""
        items = CUSTOMER_TYPE_DOCUMENT_CRITERIA.get(customer_type, CUSTOMER_TYPE_DOCUMENT_CRITERIA['other'])
        commands = [(5, 0, 0)] if include_clear else []
        for idx, (doc_name, default_selected) in enumerate(items, start=1):
            commands.append((0, 0, {
                'sequence': idx * 10,
                'name': doc_name,
                'is_selected': default_selected,
            }))
        return commands

    @api.model
    def default_get(self, fields):
        """Populate default document criteria based on the initial customer type."""
        res = super().default_get(fields)
        if 'document_criterion_ids' in fields and not res.get('document_criterion_ids'):
            ctype = res.get('customer_type') or 'pharmacy'
            res['document_criterion_ids'] = self._default_document_criteria_commands(ctype, include_clear=False)
        return res

    @api.onchange('customer_type')
    def _onchange_customer_type_defaults(self):
        """Pre-select recommended document requirements and checklist based on customer type."""
        for rec in self:
            rec.req_drug_license = True
            rec.req_pharmacist_cert = rec.customer_type == 'pharmacy'
            rec.req_hospital_permit = rec.customer_type == 'hospital'
            rec.req_gdp_cert = rec.customer_type == 'wholesaler'
            rec.req_gmp_cert = rec.customer_type == 'manufacturer'
            rec.req_research_approval = rec.customer_type == 'research'
            rec.document_criterion_ids = rec._default_document_criteria_commands(rec.customer_type)

    def _get_portal_required_criteria(self):
        """Return selected document_criterion_ids not already covered by the primary type-specific fields."""
        self.ensure_one()
        primary_names = set()
        if self.req_drug_license:
            primary_names.update({
                'Retail Pharmacy / Drug Sale Licence',
                'Hospital Registration Certificate',
                'Wholesale Pharmaceutical Distribution Licence',
                'Pharmaceutical Manufacturing Licence',
                'Laboratory Operating Licence',
                'Healthcare Facility Operating Licence',
            })
        if self.customer_type == 'pharmacy' and self.req_pharmacist_cert:
            primary_names.add('Pharmacist Registration Certificate')
        if self.customer_type == 'wholesaler' and self.req_gdp_cert:
            primary_names.add('Good Distribution Practice (GDP) Certificate (if applicable)')
        if self.customer_type == 'manufacturer' and self.req_gmp_cert:
            primary_names.add('Good Manufacturing Practice (GMP) Certificate')
        if self.customer_type == 'research' and self.req_research_approval:
            primary_names.add('NABL / ISO 15189 Accreditation Certificate (if applicable)')
        return self.document_criterion_ids.filtered(
            lambda c: c.is_selected and c.name not in primary_names
        )

    def _get_requested_documents_summary(self):
        """Returns list of human-readable requested document names for the email and portal."""
        self.ensure_one()
        if self.document_criterion_ids:
            selected_criteria = self.document_criterion_ids.filtered(lambda c: c.is_selected).mapped('name')
            if selected_criteria:
                return selected_criteria
        docs = []
        if self.req_drug_license:
            if self.customer_type == 'pharmacy':
                docs.append("Retail Drug License (Form 20/21) Document & License Number")
            elif self.customer_type == 'hospital':
                docs.append("Hospital Clinical Establishment Certificate & Registration Number")
            elif self.customer_type == 'wholesaler':
                docs.append("Wholesale Drug License (Form 20B/21B) Document & License Number")
            elif self.customer_type == 'manufacturer':
                docs.append("Drug Manufacturing License (Form 25/28) Document & License Number")
            elif self.customer_type == 'research':
                docs.append("Research / Clinical Trial Regulatory Approval Letter & License Number")
            else:
                docs.append("Regulatory Healthcare License Document & License Number")
        if self.req_pharmacist_cert:
            docs.append("Registered Pharmacist Council Certificate, Name & Registration Number")
        if self.req_hospital_permit:
            docs.append("Hospital Drug Dispensation Permit Document & Permit Number")
        if self.req_gdp_cert:
            docs.append("Good Distribution Practice (GDP) / Cold-Chain Storage Certificate & Cert Number")
        if self.req_gmp_cert:
            docs.append("Good Manufacturing Practice (GMP / WHO-GMP) Certificate & Cert Number")
        if self.req_research_approval:
            docs.append("Laboratory Accreditation (NABL / ISO) Certificate & Accreditation Number")
        if self.req_gst:
            docs.append("GST Registration Certificate & GST Number")
        if self.req_pan:
            docs.append("PAN Card Document Copy & PAN Details")
        return docs

    # -------------------------------------------------------------------------
    # MANDATORY LICENSE CRITERIA & DOCUMENTS (BASED ON CUSTOMER TYPE)
    # -------------------------------------------------------------------------
    # General / Primary License
    primary_license_no = fields.Char(
        string='License Number',
        tracking=True,
        help='Primary drug / regulatory license number.'
    )
    license_issue_date = fields.Date()
    license_expiry_date = fields.Date(tracking=True)
    license_document = fields.Binary(attachment=True)
    license_document_filename = fields.Char(string='License Filename')

    # Type 1: Pharmacy / Retailer
    pharmacy_license_no = fields.Char(
        string='Retail Drug License No. (Form 20/21)',
        tracking=True,
        help='Mandatory retail drug sale license number.'
    )
    pharmacy_license_file = fields.Binary(
        string='Retail Drug License Copy',
        attachment=True,
        help='Mandatory uploaded copy of retail drug license.'
    )
    pharmacy_license_filename = fields.Char()
    pharmacist_name = fields.Char(string='Registered Pharmacist Name')
    pharmacist_reg_no = fields.Char(
        string='Pharmacist Registration Number',
        tracking=True,
        help='State Pharmacy Council registration number.'
    )
    pharmacist_cert_file = fields.Binary(
        string='Pharmacist Council Certificate',
        attachment=True,
        help='Mandatory uploaded certificate of the registered pharmacist.'
    )
    pharmacist_cert_filename = fields.Char(string='Pharmacist Certificate Filename')
    pharmacy_license_expiry = fields.Date(string='Retail License Expiry Date')
    pharmacist_cert_expiry = fields.Date(string='Pharmacist Certificate Expiry Date')

    # Type 2: Hospital / Healthcare Institution
    hospital_reg_no = fields.Char(
        string='Clinical Establishment Reg. No.',
        tracking=True,
        help='Clinical establishment or hospital registration certificate number.'
    )
    hospital_license_file = fields.Binary(
        string='Clinical Establishment Certificate',
        attachment=True,
        help='Mandatory certificate of hospital establishment.'
    )
    hospital_license_filename = fields.Char()
    medical_superintendent = fields.Char(string='Medical Superintendent / In-Charge')
    hospital_drug_permit_no = fields.Char(
        string='Hospital Drug Dispensation Permit No.',
        tracking=True,
        help='Permit / License number for operating an in-house medical dispensary or pharmacy.'
    )
    hospital_drug_permit_file = fields.Binary(
        string='Hospital Drug Permit Document',
        attachment=True,
        help='Mandatory uploaded document for hospital drug store/permit.'
    )
    hospital_drug_permit_filename = fields.Char(string='Drug Permit Filename')
    hospital_license_expiry = fields.Date(string='Hospital Permit Expiry Date')
    hospital_drug_permit_expiry = fields.Date(string='Hospital Drug Permit Expiry Date')

    # Type 3: Wholesaler / Distributor
    wholesale_license_no = fields.Char(
        string='Wholesale Drug License No. (Form 20B/21B)',
        tracking=True,
        help='Mandatory wholesale drug distribution license number.'
    )
    wholesale_license_file = fields.Binary(
        string='Wholesale Drug License Copy',
        attachment=True,
        help='Mandatory uploaded copy of wholesale drug license.'
    )
    wholesale_license_filename = fields.Char()
    gdp_cert_no = fields.Char(
        string='GDP / Cold-Chain Storage Cert No.',
        tracking=True,
        help='Good Distribution Practice / climate-controlled warehouse certification.'
    )
    gdp_certificate_file = fields.Binary(
        string='GDP / Storage Compliance Certificate',
        attachment=True,
        help='Mandatory GDP or cold storage compliance certificate.'
    )
    gdp_certificate_filename = fields.Char(string='GDP Certificate Filename')
    wholesale_license_expiry = fields.Date(string='Wholesale License Expiry Date')
    gdp_cert_expiry = fields.Date(string='GDP Certificate Expiry Date')

    # Type 4: Pharmaceutical Manufacturer
    mfg_license_no = fields.Char(
        string='Manufacturing License No. (Form 25/28)',
        tracking=True,
        help='Mandatory pharmaceutical manufacturing license number.'
    )
    mfg_license_file = fields.Binary(
        string='Manufacturing License Certificate',
        attachment=True,
        help='Mandatory uploaded copy of manufacturing license.'
    )
    mfg_license_filename = fields.Char(string='Manufacturing License Filename')
    gmp_cert_no = fields.Char(
        string='GMP / WHO-GMP Certificate No.',
        tracking=True,
        help='Good Manufacturing Practice certificate number.'
    )
    gmp_certificate_file = fields.Binary(
        string='GMP Certificate Copy',
        attachment=True,
        help='Mandatory GMP compliance certificate.'
    )
    gmp_certificate_filename = fields.Char(string='GMP Certificate Filename')
    mfg_license_expiry = fields.Date(string='Manufacturing License Expiry Date')
    gmp_cert_expiry = fields.Date(string='GMP Certificate Expiry Date')

    # Type 5: Clinical Research / Diagnostic Lab
    research_license_no = fields.Char(
        string='Research / Trial License No.',
        tracking=True,
        help='Regulatory approval or clinical trial license number.'
    )
    research_license_file = fields.Binary(
        string='Regulatory / Ethics Approval Letter',
        attachment=True,
        help='Mandatory regulatory or institutional ethics committee approval.'
    )
    research_license_filename = fields.Char()
    lab_accreditation_no = fields.Char(
        string='Lab Accreditation No. (NABL / ISO)',
        tracking=True,
        help='Accreditation certificate number for diagnostic or analytical lab.'
    )
    lab_accreditation_file = fields.Binary(
        string='Accreditation Certificate',
        attachment=True,
        help='Mandatory lab accreditation certificate.'
    )
    lab_accreditation_filename = fields.Char(string='Accreditation Filename')
    research_license_expiry = fields.Date(string='Research License Expiry Date')
    lab_accreditation_expiry = fields.Date(string='Lab Accreditation Expiry Date')

    # Type 6: Other Healthcare Facility
    other_license_no = fields.Char(
        string='Regulatory License / Registration No.',
        tracking=True,
        help='Regulatory registration or health department permit number.'
    )
    other_license_file = fields.Binary(
        string='Regulatory License Document',
        attachment=True,
        help='Mandatory uploaded regulatory license or certificate.'
    )
    other_license_filename = fields.Char()
    other_license_expiry = fields.Date(string='Other License Expiry Date')

    # -------------------------------------------------------------------------
    # SUPPORTING DOCUMENTS SECTION (NON-MANDATORY)
    # -------------------------------------------------------------------------
    gst_number = fields.Char(
        string='GST Number',
        tracking=True,
        help='Goods and Services Tax Identification Number (optional supporting document).'
    )
    gst_document = fields.Binary(
        string='GST Certificate Copy',
        attachment=True,
        help='Optional uploaded copy of GST registration certificate.'
    )
    gst_document_filename = fields.Char(string='GST Filename')

    pan_number = fields.Char(
        string='PAN Card Details',
        tracking=True,
        help='Permanent Account Number (optional supporting document).'
    )
    pan_document = fields.Binary(
        string='PAN Card Copy',
        attachment=True,
        help='Optional uploaded copy of PAN Card.'
    )
    pan_document_filename = fields.Char(string='PAN Filename')

    additional_doc_type = fields.Selection(
        selection=[
            ('gst', 'GST Certificate'),
            ('pan', 'PAN Card'),
            ('trade_license', 'Trade / Municipal License'),
            ('iec', 'Import Export Code (IEC)'),
            ('incorporation', 'Certificate of Incorporation / Partnership Deed'),
            ('address_proof', 'Proof of Address / Utility Bill'),
            ('bank_proof', 'Cancelled Cheque / Bank Details'),
            ('msme', 'MSME / Udyam Certificate'),
            ('other', 'Other Supporting Document'),
        ],
        string='Additional Document Type',
        help='Choose an optional supporting document type to attach.'
    )
    additional_doc_number = fields.Char(string='Document / ID Number')
    additional_doc_file = fields.Binary(string='Supporting Document File', attachment=True)
    additional_doc_filename = fields.Char(string='Supporting Document Filename')
    additional_doc_expiry = fields.Date(string='Supporting Document Expiry Date')

    supporting_document_ids = fields.One2many(
        comodel_name='customer.supporting.document',
        inverse_name='customer_id',
        string='Supporting Documents',
        help='Optional supporting documents uploaded by the customer or administrator.'
    )

    # -------------------------------------------------------------------------
    # LICENSE EXPIRY & VALIDATION STATUS
    # -------------------------------------------------------------------------
    is_license_expired = fields.Boolean(
        string='License Expired',
        compute='_compute_license_status',
        store=True,
        tracking=True,
        help='True if any mandatory or uploaded license/permit has exceeded its expiration date.',
    )
    is_license_expiring_soon = fields.Boolean(
        string='License Expiring Soon',
        compute='_compute_license_status',
        store=True,
        tracking=True,
        help='True if any license expires within the next 2 days.',
    )
    earliest_license_expiry = fields.Date(
        string='Earliest Expiry Date',
        compute='_compute_license_status',
        store=True,
        help='Earliest expiry date across all submitted licenses.',
    )
    expired_license_info = fields.Char(
        string='Expired License Details',
        compute='_compute_license_status',
        store=True,
        help='Summary of which licenses have expired and their expiration dates.',
    )
    expiring_soon_license_info = fields.Char(
        string='Expiring Soon License Details',
        compute='_compute_license_status',
        store=True,
        help='Summary of licenses expiring within 2 days.',
    )
    expired_license_action = fields.Selection(
        selection=EXPIRED_LICENSE_ACTIONS,
        compute='_compute_expired_license_action',
        help='What the Settings say to do with sales to this customer when a license has expired.',
    )
    last_expiry_warning_sent_date = fields.Date(
        copy=False,
        help='Date when the 2-day license expiry warning email was last dispatched.'
    )

    @api.depends('company_id')
    def _compute_expired_license_action(self):
        for rec in self:
            company = rec.company_id or self.env.company
            rec.expired_license_action = company.pharma_expired_license_action

    def _get_all_license_expiries(self):
        """Return list of (license_label, expiry_date) for all applicable licenses."""
        self.ensure_one()
        expiries = []
        ctype = self.customer_type

        if ctype == 'pharmacy':
            if self.pharmacy_license_expiry:
                expiries.append((self.env._('Retail Drug License'), self.pharmacy_license_expiry))
            if self.pharmacist_cert_expiry:
                expiries.append((self.env._('Pharmacist Council Certificate'), self.pharmacist_cert_expiry))
        elif ctype == 'hospital':
            if self.hospital_license_expiry:
                expiries.append((self.env._('Clinical Establishment Certificate'), self.hospital_license_expiry))
            if self.hospital_drug_permit_expiry:
                expiries.append((self.env._('Hospital Drug Permit'), self.hospital_drug_permit_expiry))
        elif ctype == 'wholesaler':
            if self.wholesale_license_expiry:
                expiries.append((self.env._('Wholesale Drug License'), self.wholesale_license_expiry))
            if self.gdp_cert_expiry:
                expiries.append((self.env._('GDP / Cold-Chain Storage Certificate'), self.gdp_cert_expiry))
        elif ctype == 'manufacturer':
            if self.mfg_license_expiry:
                expiries.append((self.env._('Manufacturing License'), self.mfg_license_expiry))
            if self.gmp_cert_expiry:
                expiries.append((self.env._('GMP Compliance Certificate'), self.gmp_cert_expiry))
        elif ctype == 'research':
            if self.research_license_expiry:
                expiries.append((self.env._('Research / Trial License'), self.research_license_expiry))
            if self.lab_accreditation_expiry:
                expiries.append((self.env._('Lab Accreditation Certificate'), self.lab_accreditation_expiry))
        elif ctype == 'other':
            if self.other_license_expiry:
                expiries.append((self.env._('Regulatory License'), self.other_license_expiry))

        if self.license_expiry_date:
            expiries.append((self.env._('Primary Regulatory License'), self.license_expiry_date))

        for doc in self.supporting_document_ids:
            if doc.expiry_date:
                doc_name = dict(doc._fields['document_type'].selection).get(doc.document_type, doc.document_type)
                expiries.append((doc_name, doc.expiry_date))

        return expiries

    @api.constrains(
        'pharmacy_license_expiry', 'pharmacist_cert_expiry',
        'hospital_license_expiry', 'hospital_drug_permit_expiry',
        'wholesale_license_expiry', 'gdp_cert_expiry',
        'mfg_license_expiry', 'gmp_cert_expiry',
        'research_license_expiry', 'lab_accreditation_expiry',
        'other_license_expiry', 'license_expiry_date',
    )
    def _check_license_expiry_future_date(self):
        """Block saving non-future license expiry dates on pre-approval customer registrations."""
        today = fields.Date.today()
        for rec in self:
            if rec.state not in ('draft', 'request_sent', 'documents_received'):
                continue
            for label, exp_date in rec._get_all_license_expiries():
                if exp_date and exp_date <= today:
                    raise ValidationError(self.env._(
                        "%(label)s expiry date (%(date)s) must be a future date. "
                        "Expired or same-day licenses cannot be submitted.",
                        label=label,
                        date=exp_date,
                    ))

    @api.depends(
        'pharmacy_license_expiry', 'pharmacist_cert_expiry',
        'hospital_license_expiry', 'hospital_drug_permit_expiry',
        'wholesale_license_expiry', 'gdp_cert_expiry',
        'mfg_license_expiry', 'gmp_cert_expiry',
        'research_license_expiry', 'lab_accreditation_expiry',
        'other_license_expiry', 'license_expiry_date',
        'supporting_document_ids.expiry_date', 'customer_type'
    )
    def _compute_license_status(self):
        today = fields.Date.today()
        in_2_days = today + timedelta(days=2)
        for rec in self:
            expiries = rec._get_all_license_expiries()
            expired_items = []
            expiring_soon_items = []
            earliest = False

            for label, exp_date in expiries:
                if not exp_date:
                    continue
                if not earliest or exp_date < earliest:
                    earliest = exp_date

                if exp_date < today:
                    expired_items.append(f"{label} (expired on {exp_date})")
                elif today <= exp_date <= in_2_days:
                    days_left = (exp_date - today).days
                    day_str = "today" if days_left == 0 else ("tomorrow (1 day)" if days_left == 1 else "in 2 days")
                    expiring_soon_items.append(f"{label} (expires {day_str} on {exp_date})")

            rec.is_license_expired = bool(expired_items)
            rec.is_license_expiring_soon = bool(expiring_soon_items) and not rec.is_license_expired
            rec.earliest_license_expiry = earliest
            rec.expired_license_info = "; ".join(expired_items) if expired_items else ""
            rec.expiring_soon_license_info = "; ".join(expiring_soon_items) if expiring_soon_items else ""

    # -------------------------------------------------------------------------
    # ORM OVERRIDES & CONSTRAINTS
    # -------------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Assign registration sequence, clean binary fields, and populate default criteria."""
        cleaned_list = []
        for vals in vals_list:
            cleaned = self._clean_binary_vals(vals)
            if cleaned.get('reference', self.env._('New')) == self.env._('New'):
                cleaned['reference'] = self.env['ir.sequence'].next_by_code('customer.registration') or self.env._('New')
            if not cleaned.get('document_criterion_ids'):
                ctype = cleaned.get('customer_type') or 'pharmacy'
                cleaned['document_criterion_ids'] = self._default_document_criteria_commands(ctype, include_clear=False)
            cleaned_list.append(cleaned)
        return super().create(cleaned_list)

    def _compute_display_name(self):
        for rec in self:
            ref = rec.reference or self.env._('New')
            name = rec.name or self.env._('Customer')
            rec.display_name = f"{ref} - {name}"

    @api.constrains('gst_number', 'pan_number')
    def _check_gst_and_pan_format(self):
        """Validate Indian GSTIN (15-char) and PAN (10-char) formats when provided."""
        for rec in self:
            if rec.gst_number:
                gst = rec.gst_number.strip().upper()
                if not GST_NUMBER_REGEX.match(gst):
                    raise ValidationError(self.env._(
                        "Invalid GST Number '%(gst)s'. Please enter a valid 15-character GSTIN (e.g. 29ABCDE1234F1Z5).",
                        gst=rec.gst_number,
                    ))
            if rec.pan_number:
                pan = rec.pan_number.strip().upper()
                if not PAN_NUMBER_REGEX.match(pan):
                    raise ValidationError(self.env._(
                        "Invalid PAN Number '%(pan)s'. Please enter a valid 10-character PAN (e.g. ABCDE1234F).",
                        pan=rec.pan_number,
                    ))

    def _validate_mandatory_license_documents(self):
        """Validates that mandatory license numbers and document files for the chosen customer_type are supplied."""
        self.ensure_one()
        missing = []
        ctype = self.customer_type
        if ctype == 'pharmacy':
            if not self.pharmacy_license_no:
                missing.append("Retail Drug License No. (Form 20/21)")
            if not self.pharmacy_license_file:
                missing.append("Retail Drug License Copy upload")
            if not self.pharmacy_license_expiry:
                missing.append("Retail Drug License Expiry Date")
            if not self.pharmacist_reg_no:
                missing.append("Pharmacist Registration Number")
            if not self.pharmacist_cert_file:
                missing.append("Pharmacist Council Certificate upload")
            if not self.pharmacist_cert_expiry:
                missing.append("Pharmacist Council Certificate Expiry Date")
        elif ctype == 'hospital':
            if not self.hospital_reg_no:
                missing.append("Clinical Establishment Reg. No.")
            if not self.hospital_license_file:
                missing.append("Clinical Establishment Certificate upload")
            if not self.hospital_license_expiry:
                missing.append("Clinical Establishment Certificate Expiry Date")
            permit_crit = self.document_criterion_ids.filtered(
                lambda c: c.name == 'Hospital Pharmacy / Drug Sale Licence (if applicable)'
            )[:1]
            req_permit = permit_crit.is_selected if permit_crit else self.req_hospital_permit
            if req_permit and not (permit_crit and permit_crit.document_file):
                if not self.hospital_drug_permit_no:
                    missing.append("Hospital Drug Dispensation Permit No.")
                if not self.hospital_drug_permit_file:
                    missing.append("Hospital Drug Permit Document upload")
                if not self.hospital_drug_permit_expiry:
                    missing.append("Hospital Drug Permit Expiry Date")
        elif ctype == 'wholesaler':
            if not self.wholesale_license_no:
                missing.append("Wholesale Drug License No. (Form 20B/21B)")
            if not self.wholesale_license_file:
                missing.append("Wholesale Drug License Copy upload")
            if not self.wholesale_license_expiry:
                missing.append("Wholesale Drug License Expiry Date")
            gdp_crit = self.document_criterion_ids.filtered(
                lambda c: c.name == 'Good Distribution Practice (GDP) Certificate (if applicable)'
            )[:1]
            req_gdp = gdp_crit.is_selected if gdp_crit else self.req_gdp_cert
            if req_gdp and not (gdp_crit and gdp_crit.document_file):
                if not self.gdp_cert_no:
                    missing.append("GDP / Cold-Chain Storage Cert No.")
                if not self.gdp_certificate_file:
                    missing.append("GDP / Storage Compliance Certificate upload")
                if not self.gdp_cert_expiry:
                    missing.append("GDP / Storage Compliance Certificate Expiry Date")
        elif ctype == 'manufacturer':
            if not self.mfg_license_no:
                missing.append("Manufacturing License No. (Form 25/28)")
            if not self.mfg_license_file:
                missing.append("Manufacturing License Certificate upload")
            if not self.mfg_license_expiry:
                missing.append("Manufacturing License Expiry Date")
            if not self.gmp_cert_no:
                missing.append("GMP / WHO-GMP Certificate No.")
            if not self.gmp_certificate_file:
                missing.append("GMP Certificate Copy upload")
            if not self.gmp_cert_expiry:
                missing.append("GMP Certificate Expiry Date")
        elif ctype == 'research':
            if not self.research_license_no:
                missing.append("Research / Trial License No.")
            if not self.research_license_file:
                missing.append("Regulatory / Ethics Approval Letter upload")
            if not self.research_license_expiry:
                missing.append("Regulatory / Ethics Approval Expiry Date")
            lab_crit = self.document_criterion_ids.filtered(
                lambda c: c.name == 'NABL / ISO 15189 Accreditation Certificate (if applicable)'
            )[:1]
            req_lab = lab_crit.is_selected if lab_crit else self.req_research_approval
            if req_lab and not (lab_crit and lab_crit.document_file):
                if not self.lab_accreditation_no:
                    missing.append("Lab Accreditation No.")
                if not self.lab_accreditation_file:
                    missing.append("Accreditation Certificate upload")
                if not self.lab_accreditation_expiry:
                    missing.append("Accreditation Certificate Expiry Date")
        elif ctype == 'other':
            if not self.other_license_no:
                missing.append("Regulatory License / Registration No.")
            if not self.other_license_file:
                missing.append("Regulatory License Document upload")
            if not self.other_license_expiry:
                missing.append("Regulatory License Expiry Date")

        if missing:
            raise ValidationError(
                self.env._(
                    "The following mandatory license criteria / documents are required for %(customer_type)s:\n- %(missing)s",
                    customer_type=dict(self._fields['customer_type'].selection).get(ctype, ctype),
                    missing="\n- ".join(missing),
                )
            )

    # -------------------------------------------------------------------------
    # WORKFLOW ACTIONS
    # -------------------------------------------------------------------------
    def action_send_request(self):
        """Send a document upload and registration request email to the customer with portal link."""
        for rec in self:
            if not rec.email:
                raise UserError(self.env._("Please configure an email address for customer '%s' before sending the request.", rec.name))

            for q_line in rec.question_ids:
                q_label = q_line.question or q_line.title
                if q_line.question_type in ('simple_choice', 'multiple_choice') and not q_line.suggested_answer_ids:
                    raise UserError(self.env._(
                        "Please add at least one choice for question '%s' before sending the request.",
                        q_label,
                    ))
                if q_line.question_type == 'matrix' and (not q_line.suggested_answer_ids or not q_line.matrix_row_ids):
                    raise UserError(self.env._(
                        "Please add both choices and rows for matrix question '%s' before sending the request.",
                        q_label,
                    ))

            if not rec.access_token:
                rec.access_token = uuid.uuid4().hex

            template = self.env.ref('pharma_distribution.email_template_customer_approval_request', raise_if_not_found=False)
            if template:
                template.send_mail(rec.id, force_send=True)

            rec.state = 'request_sent'
            rec.message_post(body=self.env._("License and document request email sent to customer: %s", rec.email))

    def action_receive_documents(self):
        """Advance status to Documents Received (called upon portal submission or admin manual entry)."""
        for rec in self:
            rec.state = 'documents_received'
            if not rec.submission_date:
                rec.submission_date = fields.Datetime.now()
            rec.message_post(body=self.env._("License criteria and documents marked as received for review."))

    def _check_qa_manager_access(self):
        """Ensure only QA / Manager users (or superuser) can approve, reject, block, unblock, or reset customers."""
        if not self.env.su and not self.env.user.has_group('pharmaceutical_base.group_pharma_qa_manager'):
            raise AccessError(self.env._(
                "Only Pharmaceutical QA Manager or Admin users can approve, reject, block, unblock, or reset customer qualifications."
            ))

    def action_approve(self):
        """Admin / QA review and approval of customer registration and license."""
        self._check_qa_manager_access()
        for rec in self:
            rec._validate_mandatory_license_documents()

            # Create or update corresponding res.partner
            partner_vals = {
                'name': rec.name,
                'email': rec.email,
                'phone': rec.phone or rec.mobile,
                'street': rec.street,
                'street2': rec.street2,
                'city': rec.city,
                'state_id': rec.state_id.id if rec.state_id else False,
                'zip': rec.zip,
                'country_id': rec.country_id.id if rec.country_id else False,
                'vat': rec.gst_number or rec.pan_number or False,
                'website': rec.website,
                'customer_rank': 1,
                'is_company': True,
                'pharma_customer_id': rec.id,
                'license_scope_ids': [(6, 0, rec.license_scope_ids.ids)],
                'allowed_product_category_ids': [(6, 0, rec.allowed_product_category_ids.ids)],
            }
            if 'mobile' in self.env['res.partner']._fields and rec.mobile:
                partner_vals['mobile'] = rec.mobile

            if rec.partner_id:
                rec.partner_id.sudo().write(partner_vals)
                partner = rec.partner_id
            else:
                partner = self.env['res.partner'].sudo().create(partner_vals)
                rec.partner_id = partner.id

            rec.write({
                'state': 'approved',
                'approval_date': fields.Date.context_today(self),
                'approved_by': self.env.user.id,
            })

            # Archive previous qualification/renewal records for this customer so only the latest approved record remains active
            previous_records = self.with_context(active_test=False).search([
                ('id', '!=', rec.id),
                '|',
                ('partner_id', '=', partner.id),
                ('id', '=', rec.renewal_of_id.id if rec.renewal_of_id else 0),
            ])
            if previous_records:
                previous_records.write({'active': False})
                for prev in previous_records:
                    prev.message_post(body=self.env._(
                        "This record has been archived automatically because a renewed qualification (%s) has been approved.",
                        rec.reference or rec.name
                    ))

            # Send approval notification email to customer
            template = self.env.ref('pharma_distribution.email_template_customer_approved', raise_if_not_found=False)
            if template:
                template.send_mail(rec.id, force_send=True)

            rec.message_post(body=self.env._(
                "Customer has been reviewed and APPROVED by %(user)s. Master Partner record '%(partner)s' (ID: %(partner_id)s) is now active for Sale Orders.",
                user=self.env.user.name,
                partner=partner.name,
                partner_id=partner.id,
            ))

    def action_reject(self):
        """Reject customer qualification."""
        self._check_qa_manager_access()
        for rec in self:
            rec.state = 'rejected'
            rec.message_post(body=self.env._("Customer registration has been REJECTED by %s.", self.env.user.name))

    @api.depends('renewal_ids')
    def _compute_renewal_count(self):
        for rec in self:
            rec.renewal_count = len(rec.renewal_ids)

    def action_reset_draft(self):
        """Reset qualification to draft stage."""
        self._check_qa_manager_access()
        for rec in self:
            rec.state = 'draft'
            rec.is_blocked = False
            rec.write({
                'ai_passing_probability': 0.0,
                'ai_verdict': False,
                'ai_analysis_summary': False,
                'ai_analysis_findings_json': False,
                'ai_analyzed_at': False,
                'ai_provider_label': False,
            })
            rec.message_post(body=self.env._("Customer registration reset to Draft."))

    def action_block(self):
        """Block an approved customer and hide them from Sale Order customer selection."""
        self._check_qa_manager_access()
        for rec in self:
            rec.is_blocked = True
            rec.message_post(body=self.env._("Customer has been BLOCKED by %s.", self.env.user.name))

    def action_unblock(self):
        """Unblock a blocked customer and restore normal Sale Order eligibility."""
        self._check_qa_manager_access()
        for rec in self:
            rec.is_blocked = False
            rec.message_post(body=self.env._("Customer has been UNBLOCKED by %s.", self.env.user.name))

    def _check_ai_analysis_allowed(self):
        """Restrict AI verification to Customer Registrations in Approval Pending stage."""
        res = super()._check_ai_analysis_allowed()
        for rec in self:
            if rec.state != 'documents_received':
                raise UserError(self.env._(
                    'Analyse with AI can only be run when Customer Registration is in Approval Pending stage.'
                ))
        return res

    def _get_ai_wizard_title(self):
        """Return Customer-specific title for the AI Analysis Details popup."""
        self.ensure_one()
        return self.env._('AI Verification — %(ref)s (%(name)s)', ref=self.reference, name=self.name)

    def _prepare_ai_verification_payload(self):
        """Collect customer answers, license fields, criteria files, supporting docs, and expiries."""
        self.ensure_one()
        service = self.env['pharma.ai.verification.service']
        cfg = service.get_ai_config()
        today = fields.Date.context_today(self)
        min_days = cfg['min_expiry_days']

        type_doc_map = {
            'pharmacy': [
                ('req_drug_license', 'Retail Drug License (Form 20/21)', 'pharmacy_license_file', 'pharmacy_license_filename', 'pharmacy_license_no', 'pharmacy_license_expiry'),
                ('req_pharmacist_cert', 'Pharmacist Council Certificate', 'pharmacist_cert_file', 'pharmacist_cert_filename', 'pharmacist_reg_no', 'pharmacist_cert_expiry'),
            ],
            'hospital': [
                ('req_drug_license', 'Clinical Establishment Certificate', 'hospital_license_file', 'hospital_license_filename', 'hospital_reg_no', 'hospital_license_expiry'),
                ('req_hospital_permit', 'Hospital Drug Dispensation Permit', 'hospital_drug_permit_file', 'hospital_drug_permit_filename', 'hospital_drug_permit_no', 'hospital_drug_permit_expiry'),
            ],
            'wholesaler': [
                ('req_drug_license', 'Wholesale Drug License (Form 20B/21B)', 'wholesale_license_file', 'wholesale_license_filename', 'wholesale_license_no', 'wholesale_license_expiry'),
                ('req_gdp_cert', 'GDP / Cold-Chain Storage Certificate', 'gdp_certificate_file', 'gdp_certificate_filename', 'gdp_cert_no', 'gdp_cert_expiry'),
            ],
            'manufacturer': [
                ('req_drug_license', 'Manufacturing License (Form 25/28)', 'mfg_license_file', 'mfg_license_filename', 'mfg_license_no', 'mfg_license_expiry'),
                ('req_gmp_cert', 'GMP / WHO-GMP Certificate', 'gmp_certificate_file', 'gmp_certificate_filename', 'gmp_cert_no', 'gmp_cert_expiry'),
            ],
            'research': [
                ('req_drug_license', 'Research / Clinical Trial Approval Letter', 'research_license_file', 'research_license_filename', 'research_license_no', 'research_license_expiry'),
                ('req_research_approval', 'Lab Accreditation Certificate (NABL / ISO)', 'lab_accreditation_file', 'lab_accreditation_filename', 'lab_accreditation_no', 'lab_accreditation_expiry'),
            ],
            'other': [
                ('req_drug_license', 'Regulatory Healthcare License', 'other_license_file', 'other_license_filename', 'other_license_no', 'other_license_expiry'),
            ],
        }

        documents = []
        seen_hashes = set()

        def _append_doc(b64_val, fname, label, entered_no=None, entered_exp=None, is_req=False, allow_duplicate=False):
            doc_info = service.extract_document_payload(
                b64_val,
                fname,
                label=label,
                entered_number=entered_no,
                entered_expiry=entered_exp,
                is_required=is_req,
                today=today,
                min_expiry_days=min_days,
            )
            if doc_info['sha256']:
                if not allow_duplicate and doc_info['sha256'] in seen_hashes:
                    return
                seen_hashes.add(doc_info['sha256'])
            documents.append(doc_info)

        # 1. Required customer-type primary license slots
        for req_field, label, f_field, fn_field, no_field, exp_field in type_doc_map.get(self.customer_type, []):
            is_req = bool(self[req_field])
            if is_req or self[f_field] or self[no_field] or self[exp_field]:
                _append_doc(
                    self[f_field],
                    self[fn_field],
                    label=label,
                    entered_no=self[no_field],
                    entered_exp=self[exp_field],
                    is_req=is_req,
                    allow_duplicate=True,
                )

        # 2. Legacy/general primary license field if populated separately
        if self.license_document or self.license_expiry_date:
            _append_doc(
                self.license_document,
                self.license_document_filename,
                label='Primary Regulatory License',
                entered_no=self.primary_license_no,
                entered_exp=self.license_expiry_date,
                is_req=False,
            )

        # 3. Document criteria checklist (captures additional required items like Business Reg / Tax / Appointment Letter)
        for crit in self.document_criterion_ids.filtered(lambda c: c.is_selected or c.document_file):
            _append_doc(
                crit.document_file,
                crit.document_filename,
                label=crit.name,
                entered_no=crit.document_number,
                entered_exp=crit.expiry_date,
                is_req=crit.is_selected,
            )

        # 4. Tax & supporting documents
        if self.req_gst or self.gst_document:
            _append_doc(
                self.gst_document,
                self.gst_document_filename,
                label='GST Registration Certificate',
                entered_no=self.gst_number,
                is_req=self.req_gst,
            )
        if self.req_pan or self.pan_document:
            _append_doc(
                self.pan_document,
                self.pan_document_filename,
                label='PAN Card Document',
                entered_no=self.pan_number,
                is_req=self.req_pan,
            )
        doc_type_labels = dict(self.env['customer.supporting.document']._fields['document_type'].selection)
        for sdoc in self.supporting_document_ids:
            _append_doc(
                sdoc.document_file,
                sdoc.document_filename,
                label=doc_type_labels.get(sdoc.document_type, sdoc.document_type),
                entered_no=sdoc.document_number,
                entered_exp=sdoc.expiry_date,
                is_req=False,
            )

        # 5. Qualification Questions & Customer Answers
        qtype_labels = dict(self.env['survey.question']._fields['question_type'].selection)
        questions = []
        for idx, q in enumerate(self.question_ids, start=1):
            q_entry = {
                'sequence': idx,
                'question': q.question or q.title or '',
                'question_type': qtype_labels.get(q.question_type, q.question_type),
                'mandatory': bool(q.is_required),
                'customer_answer': q.answer or '',
            }
            if q.suggested_answer_ids:
                q_entry['available_choices'] = [a.value for a in q.suggested_answer_ids if a.value]
            if q.question_type == 'matrix' and q.matrix_row_ids:
                q_entry['matrix_rows'] = [r.value for r in q.matrix_row_ids if r.value]
            if q.question_type == 'scale':
                q_entry['scale_range'] = f"{q.scale_min} to {q.scale_max}"
            questions.append(q_entry)

        # 6. Collect combined expiry summary (deduplicated)
        extra_expiries = []
        seen_exp = set()
        for label, exp_date in self._get_all_license_expiries():
            key = (label, str(exp_date))
            if key not in seen_exp:
                seen_exp.add(key)
                extra_expiries.append({
                    'label': label,
                    'expiry_date': str(exp_date),
                    'days_remaining': (exp_date - today).days,
                })
        for crit in self.document_criterion_ids.filtered('expiry_date'):
            key = (crit.name, str(crit.expiry_date))
            if key not in seen_exp:
                seen_exp.add(key)
                extra_expiries.append({
                    'label': crit.name,
                    'expiry_date': str(crit.expiry_date),
                    'days_remaining': (crit.expiry_date - today).days,
                })

        ctype_label = dict(self._fields['customer_type'].selection).get(self.customer_type, self.customer_type)
        state_label = dict(self._fields['state'].selection).get(self.state, self.state)
        return {
            'record_kind': 'Customer Registration',
            'reference': self.reference,
            'entity_name': self.name,
            'stage_label': state_label,
            'metadata': {
                'customer_type': ctype_label,
                'email': self.email or '',
                'phone': self.phone or '',
                'mobile': self.mobile or '',
                'address': ', '.join(
                    p for p in [self.street, self.street2, self.city, self.state_id.name, self.zip, self.country_id.name] if p
                ),
                'submission_date': str(self.submission_date) if self.submission_date else '',
                'gst_number': self.gst_number or '',
                'pan_number': self.pan_number or '',
                'pharmacist_name': self.pharmacist_name or '',
                'medical_superintendent': self.medical_superintendent or '',
                'permitted_license_scopes': self.license_scope_ids.mapped('name'),
                'permitted_product_categories': self.allowed_product_category_ids.mapped('name'),
            },
            'questions': questions,
            'documents': documents,
            'additional_expiries': extra_expiries,
        }

    @staticmethod
    def _normalize_address_tuple(record):
        """Return a normalized address tuple for comparing shipping and licensed addresses."""
        return (
            (record.street or '').strip().lower(),
            (record.street2 or '').strip().lower(),
            (record.city or '').strip().lower(),
            record.state_id.id if record.state_id else False,
            (record.zip or '').strip().lower(),
            record.country_id.id if record.country_id else False,
        )

    @api.model
    def _validate_shipping_address_matches_license(self, partner, customer, shipping_partner, action_label='Sale Order'):
        """Ensure the shipping partner/address matches the customer's licensed address."""
        if not shipping_partner or not customer:
            return
        if (
            shipping_partner.commercial_partner_id != partner.commercial_partner_id
            or self._normalize_address_tuple(shipping_partner) != self._normalize_address_tuple(customer)
        ):
            raise ValidationError(self.env._(
                "%(action)s is BLOCKED - Unlicensed Shipping Address:\n\n"
                "Shipping address '%(shipping)s' does not match the licensed address registered for '%(partner)s'.\n"
                "Pharmaceutical products can only be delivered to the approved licensed address.",
                action=action_label,
                shipping=shipping_partner.display_name or shipping_partner.name,
                partner=partner.name,
            ))

    @api.model
    def _validate_partner_commercial_eligibility(self, partner, customer=None, shipping_partner=None,
                                                action_label='Sale Order confirmation', company=None):
        """Validate customer approval, block status, license expiry, and licensed shipping address.

        An expired license is handled as set in Settings for the company:
        Block raises an error, Warning lets the action go on, No Action skips
        the check.

        :param company: company of the document, the current company if empty.
        :return: the warning text to log when the license has expired and the
            setting is Warning, an empty string otherwise.
        """
        if not partner:
            raise ValidationError(self.env._("Cannot proceed with %s without a customer.", action_label))

        customer = customer or partner.pharma_customer_id or self.search([
            ('partner_id', '=', partner.id),
        ], limit=1)

        if customer and customer.is_blocked:
            raise ValidationError(self.env._(
                "%(action)s is BLOCKED:\n"
                "Customer '%(partner)s' is currently BLOCKED in Customer Registration & License Management.",
                action=action_label,
                partner=partner.name,
            ))

        is_approved = (
            partner.is_pharma_approved_customer
            or (customer and customer.state == 'approved')
        )
        if not is_approved:
            raise ValidationError(self.env._(
                "%(action)s is BLOCKED:\n"
                "Customer '%(partner)s' has not been approved in Customer Registration & License Management.",
                action=action_label,
                partner=partner.name,
            ))

        is_expired = False
        expired_details = []
        if customer:
            today = fields.Date.today()
            for label, exp_date in customer._get_all_license_expiries():
                if exp_date and exp_date < today:
                    is_expired = True
                    expired_details.append(f"{label} (Expired on: {exp_date})")

        expired_warning = ''
        license_action = (company or self.env.company).pharma_expired_license_action
        if license_action != 'none' and (
                is_expired or (customer and customer.is_license_expired) or partner.is_license_expired):
            details_str = (
                "\n".join(f"- {d}" for d in expired_details)
                if expired_details
                else ((customer and customer.expired_license_info) or self.env._("Expired License"))
            )
            if license_action == 'warning':
                expired_warning = self.env._(
                    "%(action)s done with an EXPIRED customer license (warning only, set in Settings):\n"
                    "%(details)s",
                    action=action_label,
                    details=details_str,
                )
            else:
                raise ValidationError(self.env._(
                    "%(action)s is BLOCKED - Regulatory License Expired:\n\n"
                    "Customer '%(partner)s' has one or more EXPIRED statutory pharmaceutical licenses:\n\n"
                    "%(details)s\n\n"
                    "By pharmaceutical regulatory mandate, no commercial transaction can proceed until updated, approved license documents are submitted.",
                    action=action_label,
                    partner=partner.name,
                    details=details_str,
                ))

        self._validate_shipping_address_matches_license(
            partner, customer, shipping_partner, action_label=action_label
        )
        return expired_warning

    def action_create_renewal(self):
        """Create a new renewal qualification record for this customer, linked to the same partner,
        and immediately send the document request email with portal upload link to the customer."""
        self.ensure_one()
        if not self.email:
            raise UserError(self.env._("Please configure an email address for customer '%s' before requesting renewal.", self.name))

        pending_renewal = self.renewal_ids.filtered(lambda r: r.state in ('draft', 'request_sent', 'documents_received'))
        if pending_renewal:
            raise UserError(self.env._(
                "A renewal application (%(ref)s) is already in progress for this customer in '%(status)s' status.",
                ref=pending_renewal[0].reference or pending_renewal[0].name,
                status=dict(self._fields['state'].selection).get(pending_renewal[0].state),
            ))

        vals = {
            'name': self.name,
            'customer_type': self.customer_type,
            'email': self.email,
            'phone': self.phone,
            'mobile': self.mobile,
            'street': self.street,
            'street2': self.street2,
            'city': self.city,
            'state_id': self.state_id.id if self.state_id else False,
            'zip': self.zip,
            'country_id': self.country_id.id if self.country_id else False,
            'website': self.website,
            'partner_id': self.partner_id.id if self.partner_id else False,
            'gst_number': self.gst_number,
            'pan_number': self.pan_number,
            'primary_license_no': self.primary_license_no,
            'pharmacy_license_no': self.pharmacy_license_no,
            'pharmacist_name': self.pharmacist_name,
            'pharmacist_reg_no': self.pharmacist_reg_no,
            'hospital_reg_no': self.hospital_reg_no,
            'hospital_drug_permit_no': self.hospital_drug_permit_no,
            'wholesale_license_no': self.wholesale_license_no,
            'gdp_cert_no': self.gdp_cert_no,
            'mfg_license_no': self.mfg_license_no,
            'gmp_cert_no': self.gmp_cert_no,
            'research_license_no': self.research_license_no,
            'license_scope_ids': [(6, 0, self.license_scope_ids.ids)],
            'allowed_product_category_ids': [(6, 0, self.allowed_product_category_ids.ids)],
            'req_drug_license': self.req_drug_license,
            'req_pharmacist_cert': self.req_pharmacist_cert,
            'req_gdp_cert': self.req_gdp_cert,
            'req_gmp_cert': self.req_gmp_cert,
            'req_hospital_permit': self.req_hospital_permit,
            'req_research_approval': self.req_research_approval,
            'req_gst': self.req_gst,
            'req_pan': self.req_pan,
            'custom_question_notes': self.custom_question_notes,
            'question_ids': [
                (0, 0, q._prepare_renewal_question_vals())
                for q in self.question_ids
            ],
            'document_criterion_ids': [
                (0, 0, {
                    'sequence': c.sequence,
                    'name': c.name,
                    'is_selected': c.is_selected,
                }) for c in self.document_criterion_ids
            ] if self.document_criterion_ids else self._default_document_criteria_commands(self.customer_type, include_clear=False),
            'renewal_of_id': self.id,
            'is_renewal': True,
        }
        renewal = self.create(vals)
        renewal.action_send_request()

        self.message_post(
            body=self.env._(
                "License Renewal initiated: Created record <a href='#' data-oe-model='customer' data-oe-id='%(rec_id)d'>%(rec_name)s</a> and sent document upload request to %(email)s.",
                rec_id=renewal.id,
                rec_name=renewal.reference or renewal.name,
                email=self.email,
            )
        )

        return {
            'name': self.env._('Customer License Renewal'),
            'type': 'ir.actions.act_window',
            'res_model': 'customer',
            'res_id': renewal.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_renewals(self):
        """Smart button action to view all renewals of this customer registration."""
        self.ensure_one()
        action = {
            'name': self.env._('Renewals for %s', self.name),
            'type': 'ir.actions.act_window',
            'res_model': 'customer',
            'view_mode': 'list,form',
            'domain': [('renewal_of_id', '=', self.id)],
            'context': {'default_renewal_of_id': self.id, 'default_partner_id': self.partner_id.id if self.partner_id else False},
        }
        if len(self.renewal_ids) == 1:
            action['res_id'] = self.renewal_ids.id
            action['view_mode'] = 'form'
        return action

    @api.model
    def _cron_send_license_expiry_reminders(self):
        """Daily automated scheduled action:
        Checks all active approved pharmaceutical customers whose licenses expire within 2 days,
        and sends an urgent license expiry reminder email requesting immediate renewal."""
        today = fields.Date.today()
        customers = self.search([
            ('active', '=', True),
            ('state', '=', 'approved'),
            ('email', '!=', False),
        ])
        customers._compute_license_status()

        # Target customers: license expiring soon (within 2 days), not already expired, and warning not sent today
        expiring_customers = customers.filtered(
            lambda c: c.is_license_expiring_soon
            and not c.is_license_expired
            and c.last_expiry_warning_sent_date != today
        )

        template = self.env.ref(
            'pharma_distribution.email_template_customer_license_expiring_soon',
            raise_if_not_found=False
        )
        if not template:
            return

        for customer in expiring_customers:
            if not customer.access_token:
                customer.access_token = uuid.uuid4().hex
            template.send_mail(customer.id, force_send=True)
            customer.last_expiry_warning_sent_date = today
            customer.message_post(
                body=self.env._(
                    "Urgent 2-Day License Expiry Warning sent to customer (%(email)s): %(details)s. Immediate renewal requested.",
                    email=customer.email,
                    details=customer.expiring_soon_license_info or self.env._("License expiring within 2 days")
                )
            )

    def action_send_expiry_warning(self):
        """Manually send the 2-day license expiry reminder email to this customer."""
        self.ensure_one()
        if not self.email:
            raise UserError(self.env._("Please configure an email address for customer '%s' before sending expiry warning.", self.name))
        template = self.env.ref('pharma_distribution.email_template_customer_license_expiring_soon', raise_if_not_found=False)
        if template:
            if not self.access_token:
                self.access_token = uuid.uuid4().hex
            template.send_mail(self.id, force_send=True)
            self.last_expiry_warning_sent_date = fields.Date.today()
            self.message_post(body=self.env._("2-Day license expiry warning email sent to %s.", self.email))


class CustomerSupportingDocument(models.Model):
    """Supporting Document attachment lines for Customer Qualification."""
    _name = 'customer.supporting.document'
    _description = 'Customer Supporting Document'
    _order = 'id desc'

    customer_id = fields.Many2one(
        comodel_name='customer',
        string='Customer Registration',
        required=True,
        ondelete='cascade'
    )
    document_type = fields.Selection(
        selection=[
            ('gst', 'GST Registration Certificate'),
            ('pan', 'PAN Card'),
            ('trade_license', 'Trade / Municipal License'),
            ('iec', 'Import Export Code (IEC)'),
            ('incorporation', 'Certificate of Incorporation / Partnership Deed'),
            ('address_proof', 'Address Proof / Utility Bill'),
            ('bank_proof', 'Cancelled Cheque / Bank Proof'),
            ('msme', 'MSME / Udyam Certificate'),
            ('other', 'Other Supporting Document'),
        ],
        required=True,
        default='gst',
        help='Type of supporting non-mandatory document.'
    )
    document_number = fields.Char(string='Document / ID Number')
    document_file = fields.Binary(string='Attachment / Document', required=True, attachment=True)
    document_filename = fields.Char(string='Filename')
    expiry_date = fields.Date(string='Document Expiry Date')
    notes = fields.Char(string='Remarks / Notes')

    @api.constrains('expiry_date')
    def _check_expiry_date_future(self):
        """Ensure supporting document expiry dates added to pre-approval registrations are in the future."""
        today = fields.Date.today()
        for doc in self:
            if (
                doc.expiry_date
                and doc.expiry_date <= today
                and doc.customer_id.state in ('draft', 'request_sent', 'documents_received')
            ):
                doc_name = dict(doc._fields['document_type'].selection).get(doc.document_type, doc.document_type)
                raise ValidationError(self.env._(
                    "%(doc)s expiry date (%(date)s) must be a future date.",
                    doc=doc_name,
                    date=doc.expiry_date,
                ))

    def _clean_binary_vals(self, vals):
        if not BinaryBytes or not isinstance(vals, dict):
            return vals
        cleaned = dict(vals)
        for fname, val in list(cleaned.items()):
            if isinstance(val, bytes) and fname in self._fields and self._fields[fname].type == 'binary':
                try:
                    cleaned[fname] = BinaryBytes(base64.b64decode(val, validate=True))
                except ValueError:
                    cleaned[fname] = BinaryBytes(val)
        return cleaned

    @api.model_create_multi
    def create(self, vals_list):
        """Clean binary field values before creating customer document records."""
        vals_list = [self._clean_binary_vals(v) for v in vals_list]
        return super().create(vals_list)


class CustomerQuestion(models.Model):
    """Specific compliance questions for pharmaceutical customer qualification."""
    _name = 'customer.question'
    _inherits = {'survey.question': 'survey_question_id'}
    _description = 'Customer Qualification Question'
    _order = 'sequence, id'

    survey_question_id = fields.Many2one(
        comodel_name='survey.question',
        required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    customer_id = fields.Many2one(
        comodel_name='customer',
        string='Customer Registration',
        required=True,
        ondelete='cascade',
        index=True
    )
    question = fields.Char()
    is_required = fields.Boolean(
        string='Mandatory',
        default=True,
        help='If checked, the customer must provide an answer to this question before submitting the portal form.'
    )
    answer = fields.Text(
        string='Customer Answer',
        help='Answer provided by the customer via the website portal.'
    )

    @api.model
    def default_get(self, fields):
        """Default new popup questions to Survey's Single-Select type and Mandatory enabled."""
        res = super().default_get(fields)
        if 'question_type' in fields and not res.get('question_type'):
            res['question_type'] = 'simple_choice'
        if 'is_required' in fields and 'is_required' not in res:
            res['is_required'] = True
        if 'constr_mandatory' in fields and 'constr_mandatory' not in res:
            res['constr_mandatory'] = res.get('is_required', True)
        if 'is_page' in fields:
            res['is_page'] = False
        if 'is_pharma_customer_question' in fields:
            res['is_pharma_customer_question'] = True
        return res

    @api.onchange('title')
    def _onchange_title_sync_question(self):
        for rec in self:
            if rec.title:
                rec.question = rec.title

    @api.onchange('question')
    def _onchange_question_sync_title(self):
        for rec in self:
            if rec.question:
                rec.title = rec.question

    @api.onchange('is_required')
    def _onchange_is_required_sync_constr(self):
        for rec in self:
            rec.constr_mandatory = rec.is_required

    @api.onchange('constr_mandatory')
    def _onchange_constr_sync_is_required(self):
        for rec in self:
            rec.is_required = rec.constr_mandatory

    @api.model_create_multi
    def create(self, vals_list):
        """Sync title/question & mandatory flags, and isolate delegated survey.question records."""
        prepared = []
        for vals in vals_list:
            v = dict(vals)
            if v.get('title') and not v.get('question'):
                v['question'] = v['title']
            elif v.get('question') and not v.get('title'):
                v['title'] = v['question']

            if 'is_required' in v and 'constr_mandatory' not in v:
                v['constr_mandatory'] = v['is_required']
            elif 'constr_mandatory' in v and 'is_required' not in v:
                v['is_required'] = v['constr_mandatory']
            else:
                v.setdefault('is_required', True)
                v.setdefault('constr_mandatory', v['is_required'])

            v['is_page'] = False
            v['is_pharma_customer_question'] = True
            if 'question_type' not in v and not v.get('suggested_answer_ids') and not v.get('matrix_row_ids'):
                v['question_type'] = 'text_box'
            prepared.append(v)
        return super().create(prepared)

    def write(self, vals):
        """Keep question/title and is_required/constr_mandatory synchronized on edits."""
        v = dict(vals)
        if 'title' in v and 'question' not in v:
            v['question'] = v['title']
        elif 'question' in v and 'title' not in v:
            v['title'] = v['question']
        if 'is_required' in v and 'constr_mandatory' not in v:
            v['constr_mandatory'] = v['is_required']
        elif 'constr_mandatory' in v and 'is_required' not in v:
            v['is_required'] = v['constr_mandatory']
        return super().write(v)

    def unlink(self):
        """Clean up delegated pharma survey.question records when customer questions are deleted."""
        survey_questions = self.mapped('survey_question_id').filtered(
            lambda sq: sq.is_pharma_customer_question and not sq.survey_id
        )
        res = super().unlink()
        if survey_questions:
            still_used = self.sudo().search([
                ('survey_question_id', 'in', survey_questions.ids),
            ]).mapped('survey_question_id')
            (survey_questions - still_used).sudo().unlink()
        return res

    def _prepare_renewal_question_vals(self):
        """Return creation values copying question type, options, and choices for renewal."""
        self.ensure_one()
        return {
            'sequence': self.sequence,
            'question': self.question or self.title,
            'title': self.title or self.question,
            'description': self.description,
            'is_required': self.is_required,
            'constr_mandatory': self.constr_mandatory,
            'question_type': self.question_type or 'text_box',
            'scale_min': self.scale_min,
            'scale_max': self.scale_max,
            'scale_min_label': self.scale_min_label,
            'scale_max_label': self.scale_max_label,
            'matrix_subtype': self.matrix_subtype,
            'suggested_answer_ids': [
                (0, 0, {
                    'sequence': ans.sequence,
                    'value': ans.value,
                    'value_image': ans.value_image or False,
                    'value_image_filename': ans.value_image_filename or False,
                }) for ans in self.suggested_answer_ids
            ],
            'matrix_row_ids': [
                (0, 0, {
                    'sequence': row.sequence,
                    'value': row.value,
                }) for row in self.matrix_row_ids
            ],
        }


class CustomerDocumentCriterion(models.Model):
    """Per-customer-type document and license criteria checklist."""
    _name = 'customer.document.criterion'
    _description = 'Customer Document & License Criterion'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    customer_id = fields.Many2one(
        comodel_name='customer',
        string='Customer Registration',
        required=True,
        ondelete='cascade',
        index=True,
    )
    name = fields.Char(string='Document / License Criterion', required=True)
    is_selected = fields.Boolean(string='Required', default=True)
    is_mandatory_locked = fields.Boolean(
        compute='_compute_is_mandatory_locked',
        string='Mandatory Locked',
    )
    document_number = fields.Char(string='Document / License No.')
    expiry_date = fields.Date()
    document_file = fields.Binary(string='Uploaded Document', attachment=True)
    document_filename = fields.Char()

    @api.depends('name')
    def _compute_is_mandatory_locked(self):
        for rec in self:
            rec.is_mandatory_locked = rec.name in _LOCKED_MANDATORY_CRITERIA

    @api.onchange('is_selected')
    def _onchange_is_selected_keep_mandatory(self):
        for rec in self:
            if rec.name in _LOCKED_MANDATORY_CRITERIA and not rec.is_selected:
                rec.is_selected = True

    @api.model_create_multi
    def create(self, vals_list):
        """Force always-required primary pharmacy criteria to remain ticked on creation."""
        prepared = []
        for vals in vals_list:
            v = dict(vals)
            if v.get('name') in _LOCKED_MANDATORY_CRITERIA:
                v['is_selected'] = True
            prepared.append(v)
        return super().create(prepared)

    def write(self, vals):
        """Prevent unticking always-required primary pharmacy criteria."""
        if 'is_selected' in vals and not vals['is_selected']:
            locked_names = [
                (vals.get('name') or rec.name)
                for rec in self
                if (vals.get('name') or rec.name) in _LOCKED_MANDATORY_CRITERIA
            ]
            if locked_names:
                raise ValidationError(self.env._(
                    "%(criteria)s cannot be unticked because they are always required on the registration portal.",
                    criteria=", ".join(sorted(set(locked_names))),
                ))
        return super().write(vals)
