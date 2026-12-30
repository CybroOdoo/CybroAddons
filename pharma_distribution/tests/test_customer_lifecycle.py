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
"""Tests for customer onboarding helpers, license checks, renewal and reminders."""
import base64
from datetime import timedelta

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval
try:
    from odoo.tools.binary import BinaryBytes
except ImportError:
    BinaryBytes = None

from .common import GIF_B64, PharmaDistributionCommon

ALL_TYPES = ('pharmacy', 'hospital', 'wholesaler', 'manufacturer', 'research', 'other')


@tagged('post_install', '-at_install')
class TestCustomerLifecycle(PharmaDistributionCommon):
    """Customer registration: defaults, documents, license status, renewal and reminders."""

    def test_01_onchange_type_sets_scopes_and_requirements(self):
        """Customer type pre-selects license scopes, required documents and checklist."""
        expected = {
            'pharmacy': 'schedule_h',
            'hospital': 'cold_chain',
            'wholesaler': 'medical_device',
            'manufacturer': 'schedule_x',
            'research': 'clinical_trial',
        }
        for ctype, code in expected.items():
            rec = self.Customer.new({'customer_type': ctype})
            rec._onchange_customer_type_set_license_scopes()
            self.assertIn(code, rec.license_scope_ids.mapped('code'), ctype)
        empty = self.Customer.new({'customer_type': False})
        self.assertIsNone(empty._onchange_customer_type_set_license_scopes())

        hospital = self.Customer.new({'customer_type': 'hospital'})
        hospital._onchange_customer_type_defaults()
        self.assertTrue(hospital.req_hospital_permit)
        self.assertFalse(hospital.req_pharmacist_cert)
        self.assertIn('Hospital Registration Certificate',
                      hospital.document_criterion_ids.mapped('name'))

        defaults = self.Customer.default_get(['customer_type', 'document_criterion_ids'])
        names = [cmd[2]['name'] for cmd in defaults['document_criterion_ids']]
        self.assertIn('Retail Pharmacy / Drug Sale Licence', names)

    def test_02_clean_binary_vals(self):
        """Raw base64 bytes are decoded; non-base64 bytes are kept as-is."""
        cust = self.Customer.create(self._pharmacy_vals())
        cleaned = cust._clean_binary_vals({'pharmacy_license_file': GIF_B64, 'name': 'X'})
        if BinaryBytes is not None:
            self.assertIsInstance(cleaned['pharmacy_license_file'], BinaryBytes)
            self.assertEqual(bytes(cleaned['pharmacy_license_file']), base64.b64decode(GIF_B64))
            self.assertEqual(cleaned['name'], 'X')
            raw = cust._clean_binary_vals({'pharmacy_license_file': b'not*base64'})
            self.assertEqual(bytes(raw['pharmacy_license_file']), b'not*base64')
        else:
            self.assertEqual(cleaned['pharmacy_license_file'], GIF_B64)
            self.assertEqual(cleaned['name'], 'X')
            raw = cust._clean_binary_vals({'pharmacy_license_file': b'not*base64'})
            self.assertEqual(raw['pharmacy_license_file'], b'not*base64')
        self.assertEqual(cust._clean_binary_vals(None), None)
        self.assertTrue(cust.display_name.endswith(' - Common Pharmacy'))

    def test_03_portal_required_criteria(self):
        """Primary license criteria are excluded from the extra portal uploads."""
        flags = {
            'req_drug_license': True, 'req_pharmacist_cert': True, 'req_gdp_cert': True,
            'req_gmp_cert': True, 'req_research_approval': True,
        }
        excluded = {
            'pharmacy': 'Pharmacist Registration Certificate',
            'wholesaler': 'Wholesale Pharmaceutical Distribution Licence',
            'manufacturer': 'Good Manufacturing Practice (GMP) Certificate',
            'research': 'Laboratory Operating Licence',
        }
        for ctype, name in excluded.items():
            rec = self.Customer.new(dict(flags, customer_type=ctype))
            rec.document_criterion_ids = rec._default_document_criteria_commands(ctype)
            rec.document_criterion_ids.is_selected = True
            required = rec._get_portal_required_criteria().mapped('name')
            self.assertNotIn(name, required, ctype)
            self.assertIn('Tax Registration Certificate', required, ctype)

    def test_04_requested_documents_summary(self):
        """Without checklist selections the summary lists documents from request flags."""
        flags = {
            'req_drug_license': True, 'req_pharmacist_cert': True, 'req_hospital_permit': True,
            'req_gdp_cert': True, 'req_gmp_cert': True, 'req_research_approval': True,
            'req_gst': True, 'req_pan': True,
        }
        first_doc = {
            'pharmacy': 'Retail Drug License',
            'hospital': 'Hospital Clinical Establishment',
            'wholesaler': 'Wholesale Drug License',
            'manufacturer': 'Drug Manufacturing License',
            'research': 'Research / Clinical Trial',
            'other': 'Regulatory Healthcare License',
        }
        for ctype, prefix in first_doc.items():
            rec = self.Customer.new(dict(flags, customer_type=ctype, document_criterion_ids=False))
            docs = rec._get_requested_documents_summary()
            self.assertTrue(docs[0].startswith(prefix), ctype)
            self.assertEqual(len(docs), 8)
            self.assertEqual(docs[-1], 'PAN Card Document Copy & PAN Details')

        cust = self.Customer.create(self._pharmacy_vals())
        self.assertIn('Retail Pharmacy / Drug Sale Licence', cust._get_requested_documents_summary())

    def test_05_license_expiries_per_type(self):
        """Every customer type reports its own license expiries plus primary and supporting documents."""
        fields_by_type = {
            'pharmacy': ('pharmacy_license_expiry', 'pharmacist_cert_expiry'),
            'hospital': ('hospital_license_expiry', 'hospital_drug_permit_expiry'),
            'wholesaler': ('wholesale_license_expiry', 'gdp_cert_expiry'),
            'manufacturer': ('mfg_license_expiry', 'gmp_cert_expiry'),
            'research': ('research_license_expiry', 'lab_accreditation_expiry'),
            'other': ('other_license_expiry',),
        }
        for ctype, fnames in fields_by_type.items():
            vals = {fname: self.future for fname in fnames}
            vals.update({
                'customer_type': ctype,
                'license_expiry_date': self.future,
                'supporting_document_ids': [(0, 0, {
                    'document_type': 'gst',
                    'expiry_date': self.future,
                    'document_file': BinaryBytes(base64.b64decode(GIF_B64)) if BinaryBytes else GIF_B64,
                })],
            })
            rec = self.Customer.new(vals)
            expiries = rec._get_all_license_expiries()
            self.assertEqual(len(expiries), len(fnames) + 2, ctype)
            self.assertIn('GST Registration Certificate', [label for label, _date in expiries])

        with self.assertRaises(ValidationError):
            self.Customer.create(self._pharmacy_vals(pharmacy_license_expiry=self.today))

    def test_06_license_status_expiring_and_expired(self):
        """Approved customers flag licenses expiring within 2 days and expired licenses."""
        cust = self._create_approved_pharmacy()
        self.assertFalse(cust.is_license_expiring_soon)
        cust.write({
            'pharmacist_cert_expiry': self.today + timedelta(days=1),
            'license_expiry_date': self.today,
            'supporting_document_ids': [(0, 0, {
                'document_type': 'pan',
                'document_file': GIF_B64,
                'expiry_date': self.today + timedelta(days=2),
            })],
        })
        self.assertTrue(cust.is_license_expiring_soon)
        self.assertFalse(cust.is_license_expired)
        self.assertIn('tomorrow', cust.expiring_soon_license_info)
        self.assertIn('today', cust.expiring_soon_license_info)
        self.assertIn('in 2 days', cust.expiring_soon_license_info)
        self.assertEqual(cust.earliest_license_expiry, self.today)

        cust.write({'pharmacy_license_expiry': self.today - timedelta(days=1)})
        self.assertTrue(cust.is_license_expired)
        self.assertFalse(cust.is_license_expiring_soon)
        self.assertIn('Retail Drug License', cust.expired_license_info)
        with self.assertRaisesRegex(ValidationError, 'Regulatory License Expired'):
            self.Customer._validate_partner_commercial_eligibility(cust.partner_id, customer=cust)

    def test_07_gst_and_pan_format(self):
        """GSTIN and PAN numbers must follow the Indian formats."""
        cust = self.Customer.create(self._pharmacy_vals(gst_number='29ABCDE1234F1Z5', pan_number='ABCDE1234F'))
        self.assertEqual(cust.gst_number, '29ABCDE1234F1Z5')
        with self.assertRaisesRegex(ValidationError, 'Invalid GST'), self.env.cr.savepoint():
            cust.write({'gst_number': 'GST123'})
        with self.assertRaisesRegex(ValidationError, 'Invalid PAN'):
            cust.write({'pan_number': 'PAN123'})

    def test_08_mandatory_documents_per_type(self):
        """Approval lists the missing mandatory license data for every customer type."""
        expected = {
            'pharmacy': 'Pharmacist Council Certificate Expiry Date',
            'hospital': 'Hospital Drug Permit Expiry Date',
            'wholesaler': 'GDP / Storage Compliance Certificate Expiry Date',
            'manufacturer': 'GMP Certificate Expiry Date',
            'research': 'Accreditation Certificate Expiry Date',
            'other': 'Regulatory License Expiry Date',
        }
        for ctype, last_missing in expected.items():
            cust = self.Customer.create({
                'name': f'Empty {ctype}',
                'customer_type': ctype,
                'email': f'{ctype}@example.com',
            })
            cust.document_criterion_ids.is_selected = True
            with self.assertRaisesRegex(ValidationError, last_missing):
                cust._validate_mandatory_license_documents()

        hospital = self.Customer.create({
            'name': 'Complete Hospital',
            'customer_type': 'hospital',
            'email': 'hospital@example.com',
            'hospital_reg_no': 'HOSP-1',
            'hospital_license_file': GIF_B64,
            'hospital_license_expiry': self.future,
        })
        hospital.action_send_request()
        hospital.action_receive_documents()
        hospital.action_approve()
        self.assertEqual(hospital.state, 'approved')
        self.assertEqual(hospital.partner_id.pharma_customer_id, hospital)

    def test_09_send_request_and_access_checks(self):
        """Requests need an email; workflow decisions need the QA manager group."""
        with self.assertRaises(UserError):
            self.Customer.new({'name': 'No Mail', 'customer_type': 'pharmacy'}).action_send_request()
        cust = self.Customer.create(self._pharmacy_vals())
        cust.action_send_request()
        self.assertTrue(cust.access_token)
        user = self.env['res.users'].create({
            'name': 'Plain Sales User',
            'login': 'plain_sales_user_pd',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        for method in ('action_approve', 'action_reject', 'action_block',
                       'action_unblock', 'action_reset_draft'):
            with self.assertRaises(AccessError):
                getattr(cust.with_user(user), method)()

    def test_10_scope_write_syncs_partner(self):
        """Changing license scopes on a registration is mirrored on the partner."""
        cust = self._create_approved_pharmacy()
        cust.write({'license_scope_ids': [(6, 0, [self.scope_otc.id, self.scope_rx.id])]})
        self.assertEqual(cust.partner_id.license_scope_ids, self.scope_otc | self.scope_rx)

    def test_11_renewal_flow_archives_previous(self):
        """Renewal copies the registration, blocks duplicates, and archives the original on approval."""
        with self.assertRaises(UserError):
            self.Customer.new({'name': 'No Mail', 'customer_type': 'pharmacy'}).action_create_renewal()
        cust = self._create_approved_pharmacy()
        cust.question_ids = [(0, 0, {'question': 'Do you store Schedule X drugs?'})]
        action = cust.action_create_renewal()
        renewal = self.Customer.browse(action['res_id'])
        self.assertTrue(renewal.is_renewal)
        self.assertEqual(renewal.renewal_of_id, cust)
        self.assertEqual(renewal.state, 'request_sent')
        self.assertEqual(renewal.partner_id, cust.partner_id)
        self.assertEqual(renewal.question_ids.question, 'Do you store Schedule X drugs?')
        self.assertEqual(cust.renewal_count, 1)
        self.assertEqual(cust.action_view_renewals()['res_id'], renewal.id)
        with self.assertRaisesRegex(UserError, 'already in progress'):
            cust.action_create_renewal()

        renewal.write({
            'pharmacy_license_file': GIF_B64,
            'pharmacy_license_expiry': self.future + timedelta(days=365),
            'pharmacist_cert_file': GIF_B64,
            'pharmacist_cert_expiry': self.future + timedelta(days=365),
        })
        renewal.action_receive_documents()
        renewal.action_approve()
        self.assertEqual(renewal.state, 'approved')
        self.assertFalse(cust.active)
        self.assertTrue(renewal.partner_id.is_pharma_approved_customer)

    def test_12_commercial_eligibility_checks(self):
        """Missing, unapproved, blocked partners and unlicensed shipping addresses are refused."""
        with self.assertRaises(ValidationError):
            self.Customer._validate_partner_commercial_eligibility(self.env['res.partner'])
        stranger = self.env['res.partner'].create({'name': 'Stranger'})
        with self.assertRaisesRegex(ValidationError, 'has not been approved'):
            self.Customer._validate_partner_commercial_eligibility(stranger)

        cust = self._create_approved_pharmacy(street='1 Licensed Road', city='Kochi')
        partner = cust.partner_id
        same_address = self.env['res.partner'].create({
            'name': 'Same Address', 'parent_id': partner.id, 'type': 'delivery',
            'street': '1 Licensed Road', 'city': 'Kochi',
        })
        self.Customer._validate_partner_commercial_eligibility(partner, shipping_partner=same_address)
        other_address = self.env['res.partner'].create({
            'name': 'Other Address', 'parent_id': partner.id, 'type': 'delivery',
            'street': '9 Unlicensed Lane', 'city': 'Kochi',
        })
        with self.assertRaisesRegex(ValidationError, 'Unlicensed Shipping Address'):
            self.Customer._validate_partner_commercial_eligibility(partner, shipping_partner=other_address)

        cust.action_block()
        with self.assertRaisesRegex(ValidationError, 'BLOCKED'):
            self.Customer._validate_partner_commercial_eligibility(partner)

    def test_13_expiry_reminder_cron_and_manual(self):
        """The reminder cron and the manual button mail customers whose licenses expire soon."""
        cust = self._create_approved_pharmacy()
        cust.write({'pharmacist_cert_expiry': self.today + timedelta(days=1)})
        cust.access_token = False
        self.Customer._cron_send_license_expiry_reminders()
        self.assertEqual(cust.last_expiry_warning_sent_date, self.today)
        self.assertTrue(cust.access_token)

        cust.last_expiry_warning_sent_date = False
        cust.access_token = False
        cust.action_send_expiry_warning()
        self.assertEqual(cust.last_expiry_warning_sent_date, self.today)
        with self.assertRaises(UserError):
            self.Customer.new({'name': 'No Mail', 'customer_type': 'pharmacy'}).action_send_expiry_warning()

    def test_14_supporting_and_uploaded_documents(self):
        """Supporting documents need a future expiry before approval; uploads are listed."""
        cust = self.Customer.create(self._pharmacy_vals())
        with self.assertRaisesRegex(ValidationError, 'must be a future date'):
            self.env['customer.supporting.document'].create({
                'customer_id': cust.id,
                'document_type': 'gst',
                'document_file': GIF_B64,
                'expiry_date': self.today,
            })
        doc = self.env['customer.supporting.document'].create({
            'customer_id': cust.id,
            'document_type': 'pan',
            'document_file': GIF_B64,
            'expiry_date': self.future,
        })
        self.assertTrue(doc.document_file)
        criterion = cust.document_criterion_ids[:1]
        criterion.write({'document_file': BinaryBytes(base64.b64decode(GIF_B64)) if BinaryBytes else GIF_B64, 'document_filename': 'a.gif'})
        self.assertEqual(cust.uploaded_document_criterion_ids, criterion)

    def test_15_inherited_survey_question_types_and_isolation(self):
        """Inherited survey.question lines sync fields, respect Pharma ACLs, stay out of Survey menus, and copy on renewal."""
        pharma_user = self.env['res.users'].create({
            'name': 'Pharma Question User',
            'login': 'pharma_q_user',
            'group_ids': [(6, 0, [self.env.ref('pharmaceutical_base.group_pharma_role_user').id])],
        })
        cust = self.Customer.with_user(pharma_user).create(self._pharmacy_vals(email='qtest@pharmacy.example'))

        # Empty simple_choice should block sending request
        q_empty = self.env['customer.question'].with_user(pharma_user).create({
            'customer_id': cust.id,
            'title': 'Empty Choice Q',
            'question_type': 'simple_choice',
        })
        self.assertEqual(q_empty.question, 'Empty Choice Q')
        self.assertTrue(q_empty.is_pharma_customer_question)
        with self.assertRaisesRegex(UserError, 'at least one choice'):
            cust.with_user(pharma_user).action_send_request()

        # Add choices (including an image choice) and a scale + matrix question
        q_empty.with_user(pharma_user).write({
            'suggested_answer_ids': [
                (0, 0, {'value': 'Yes', 'value_image': BinaryBytes(base64.b64decode(GIF_B64)) if BinaryBytes else GIF_B64, 'value_image_filename': 'yes.gif'}),
                (0, 0, {'value': 'No'}),
            ],
        })
        q_scale = self.env['customer.question'].with_user(pharma_user).create({
            'customer_id': cust.id,
            'title': 'Cold Chain Rating',
            'question_type': 'scale',
            'scale_min': 1,
            'scale_max': 5,
            'is_required': False,
        })
        self.assertFalse(q_scale.constr_mandatory)

        q_matrix = self.env['customer.question'].with_user(pharma_user).create({
            'customer_id': cust.id,
            'title': 'Facility Audit Matrix',
            'question_type': 'matrix',
            'suggested_answer_ids': [(0, 0, {'value': 'Compliant'}), (0, 0, {'value': 'N/A'})],
            'matrix_row_ids': [(0, 0, {'value': 'HVAC'}), (0, 0, {'value': 'Pest Control'})],
        })

        # Survey menus must exclude pharma customer questions and their answers
        sq_domain = self.env.ref('survey.action_survey_question_form').domain
        sq_action_domain = safe_eval(sq_domain)
        self.assertFalse(self.env['survey.question'].search(sq_action_domain + [('id', '=', q_empty.survey_question_id.id)]))
        ans_domain = safe_eval(self.env.ref('survey.survey_question_answer_action').domain)
        self.assertFalse(self.env['survey.question.answer'].search(ans_domain + [('id', 'in', q_matrix.suggested_answer_ids.ids)]))

        # Approve (as QA Manager / admin) and renew -> question types, choices, scale, and matrix rows are preserved
        cust.with_user(pharma_user).action_send_request()
        cust.with_user(pharma_user).action_receive_documents()
        cust.with_user(self.env.user).action_approve()
        action = cust.with_user(self.env.user).action_create_renewal()
        renewal = self.Customer.browse(action['res_id'])
        ren_choice = renewal.question_ids.filtered(lambda q: q.question == 'Empty Choice Q')
        self.assertEqual(ren_choice.question_type, 'simple_choice')
        self.assertEqual(ren_choice.suggested_answer_ids.mapped('value'), ['Yes', 'No'])
        ren_scale = renewal.question_ids.filtered(lambda q: q.question == 'Cold Chain Rating')
        self.assertEqual((ren_scale.scale_min, ren_scale.scale_max, ren_scale.is_required), (1, 5, False))
        ren_matrix = renewal.question_ids.filtered(lambda q: q.question == 'Facility Audit Matrix')
        self.assertEqual(ren_matrix.matrix_row_ids.mapped('value'), ['HVAC', 'Pest Control'])

        # Deleting customer.question cleans up delegated survey.question
        orphaned_sq_id = q_empty.survey_question_id.id
        q_empty.with_user(pharma_user).unlink()
        self.assertFalse(self.env['survey.question'].browse(orphaned_sq_id).exists())

    def test_16_locked_pharmacy_mandatory_criteria(self):
        """Retail Drug License and Pharmacist Registration Certificate stay ticked and locked."""
        cust = self.Customer.create(self._pharmacy_vals(email='locked@pharmacy.example'))
        locked_names = ('Retail Pharmacy / Drug Sale Licence', 'Pharmacist Registration Certificate')
        locked_rows = cust.document_criterion_ids.filtered(lambda c: c.name in locked_names)
        other_rows = cust.document_criterion_ids.filtered(lambda c: c.name == 'Business Registration Certificate')

        self.assertEqual(len(locked_rows), 2)
        for row in locked_rows:
            self.assertTrue(row.is_selected)
            self.assertTrue(row.is_mandatory_locked)
            with self.assertRaises(ValidationError):
                row.write({'is_selected': False})

        # Even if created explicitly with is_selected=False, ORM enforces True
        forced = self.env['customer.document.criterion'].create({
            'customer_id': cust.id,
            'name': 'Retail Pharmacy / Drug Sale Licence',
            'is_selected': False,
        })
        self.assertTrue(forced.is_selected)
        self.assertTrue(forced.is_mandatory_locked)

        # Other criteria remain freely editable
        self.assertFalse(other_rows.is_mandatory_locked)
        other_rows.write({'is_selected': False})
        self.assertFalse(other_rows.is_selected)
