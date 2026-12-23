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
"""Tests for pharma_distribution portal HTTP controller routes."""
import base64
from datetime import timedelta
from io import BytesIO

from odoo import fields
from odoo.tests.common import HttpCase
from odoo.tools.binary import BinaryBytes

GIF_BYTES = base64.b64decode(b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')


class TestPortalController(HttpCase):
    """Test suite for portal registration and document download routes."""

    def test_portal_registration_token_access(self):
        """Verify portal registration route rejects invalid tokens and renders for valid tokens."""
        cust = self.env['customer'].create({
            'name': 'Portal Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'portal@pharmacy.example',
        })
        cust.action_send_request()

        bad_resp = self.url_open(f'/pharma/customer/registration/{cust.id}?access_token=invalid_token')
        self.assertEqual(bad_resp.status_code, 200)
        self.assertIn(b'403', bad_resp.content)

        good_resp = self.url_open(f'/pharma/customer/registration/{cust.id}?access_token={cust.access_token}')
        self.assertEqual(good_resp.status_code, 200)
        self.assertIn(b'Portal Test Pharmacy', good_resp.content)
        self.assertIn(b'Retail Drug License No. (Form 20/21)', good_resp.content)
        self.assertIn(b'name="pharmacy_license_no"', good_resp.content)
        self.assertIn(b'name="pharmacy_license_file"', good_resp.content)
        self.assertIn(b'Business Registration Certificate', good_resp.content)
        self.assertIn(b'Optional / Tax IDs', good_resp.content)
        self.assertNotIn(b'pharma-hero-type-pill', good_resp.content)
        self.assertNotIn(b'Facility Information', good_resp.content)
        self.assertNotIn(b'Mandatory Licenses', good_resp.content)
        self.assertNotIn(b'Pharmacist Council Registration', good_resp.content)
        self.assertNotIn(b'QA Questionnaire', good_resp.content)
        self.assertNotIn(b'Please verify all license numbers, expiry dates, and attached documents are accurate before submitting.', good_resp.content)

    def test_portal_manufacturer_gmp_certificate(self):
        """A manufacturer's license and GMP certificate numbers are saved from the portal form."""
        cust = self.env['customer'].create({
            'name': 'Portal Test Manufacturer',
            'customer_type': 'manufacturer',
            'email': 'portal@manufacturer.example',
        })
        cust.action_send_request()
        future_str = (fields.Date.today() + timedelta(days=180)).strftime('%Y-%m-%d')
        payload = {
            'access_token': cust.access_token,
            'mfg_license_no': 'MFG-1122',
            'mfg_license_expiry': future_str,
            'gmp_cert_no': 'GMP-3344',
            'gmp_cert_expiry': future_str,
        }
        files = {
            'mfg_license_file': ('mfg.gif', BytesIO(GIF_BYTES), 'image/gif'),
            'gmp_certificate_file': ('gmp.gif', BytesIO(GIF_BYTES), 'image/gif'),
        }
        for criterion in cust._get_portal_required_criteria():
            payload[f'criterion_expiry_{criterion.id}'] = future_str
            files[f'criterion_file_{criterion.id}'] = ('doc.gif', BytesIO(GIF_BYTES), 'image/gif')
        response = self.opener.post(
            f'{self.base_url()}/pharma/customer/registration/{cust.id}/submit',
            data=payload, files=files)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Documents Successfully Submitted!', response.content)
        self.assertEqual(cust.state, 'documents_received')
        self.assertEqual((cust.mfg_license_no, cust.gmp_cert_no), ('MFG-1122', 'GMP-3344'))

    def test_portal_question_types_rendering_and_submission(self):
        """Verify all inherited Survey question types render, serve choice images, validate, and save via portal."""
        cust = self.env['customer'].create({
            'name': 'Multi Question Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'mq@pharmacy.example',
        })
        # Clear default checklist criteria requiring separate uploads to test pure question + primary license flow
        cust.document_criterion_ids.filtered(
            lambda c: c.name not in ('Retail Pharmacy / Drug Sale Licence', 'Pharmacist Registration Certificate')
        ).write({'is_selected': False})

        q_single = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'License Tier',
            'question_type': 'simple_choice',
            'suggested_answer_ids': [
                (0, 0, {'value': 'Retail', 'value_image': BinaryBytes(GIF_BYTES), 'value_image_filename': 'opt.gif'}),
                (0, 0, {'value': 'Chain'}),
            ],
        })
        q_multi = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Storage Zones',
            'question_type': 'multiple_choice',
            'suggested_answer_ids': [
                (0, 0, {'value': 'Ambient'}),
                (0, 0, {'value': 'Cold 2-8C'}),
            ],
        })
        q_short = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'City Zone',
            'question_type': 'char_box',
        })
        q_long = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Quality Notes',
            'question_type': 'text_box',
        })
        q_num = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Refrigerators Count',
            'question_type': 'numerical_box',
        })
        q_date = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Inspection Date',
            'question_type': 'date',
        })
        q_dt = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Audit Slot',
            'question_type': 'datetime',
        })
        q_scale = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Readiness Score',
            'question_type': 'scale',
            'scale_min': 1,
            'scale_max': 5,
        })
        q_matrix = self.env['customer.question'].create({
            'customer_id': cust.id,
            'title': 'Equipment Status',
            'question_type': 'matrix',
            'suggested_answer_ids': [(0, 0, {'value': 'OK'}), (0, 0, {'value': 'Issue'})],
            'matrix_row_ids': [(0, 0, {'value': 'Fridge A'}), (0, 0, {'value': 'Sensor B'})],
        })

        cust.action_send_request()
        page_resp = self.url_open(f'/pharma/customer/registration/{cust.id}?access_token={cust.access_token}')
        self.assertEqual(page_resp.status_code, 200)
        for label in (b'License Tier', b'Storage Zones', b'Cold 2-8C', b'Equipment Status', b'Fridge A'):
            self.assertIn(label, page_resp.content)

        # Choice image endpoint check
        choice_with_img = q_single.suggested_answer_ids[0]
        bad_img = self.url_open(f'/pharma/customer/question/choice_image/{cust.id}/{choice_with_img.id}?access_token=wrong')
        self.assertIn(b'403', bad_img.content)
        good_img = self.url_open(f'/pharma/customer/question/choice_image/{cust.id}/{choice_with_img.id}?access_token={cust.access_token}')
        self.assertEqual(good_img.status_code, 200)
        self.assertEqual(good_img.content, GIF_BYTES)

        future_str = (fields.Date.today() + timedelta(days=180)).strftime('%Y-%m-%d')
        form_url = f'/pharma/customer/registration/{cust.id}/submit'
        payload = [
            ('access_token', cust.access_token),
            ('pharmacy_license_no', 'DL-9988'),
            ('pharmacy_license_expiry', future_str),
            ('pharmacist_reg_no', 'SPC-4455'),
            ('pharmacist_cert_expiry', future_str),
            ('pharmacist_name', 'Dr. Portal'),
            (f'question_answer_{q_single.id}', str(choice_with_img.id)),
            (f'question_answer_{q_multi.id}', str(q_multi.suggested_answer_ids[0].id)),
            (f'question_answer_{q_multi.id}', str(q_multi.suggested_answer_ids[1].id)),
            (f'question_answer_{q_short.id}', 'South'),
            (f'question_answer_{q_long.id}', 'GDP ready'),
            (f'question_answer_{q_num.id}', '4'),
            (f'question_answer_{q_date.id}', future_str),
            (f'question_answer_{q_dt.id}', f'{future_str}T10:30'),
            (f'question_answer_{q_scale.id}', '5'),
            (f'question_answer_{q_matrix.id}_row_{q_matrix.matrix_row_ids[0].id}', str(q_matrix.suggested_answer_ids[0].id)),
            (f'question_answer_{q_matrix.id}_row_{q_matrix.matrix_row_ids[1].id}', str(q_matrix.suggested_answer_ids[1].id)),
        ]
        files = {
            'pharmacy_license_file': ('dl.gif', BytesIO(GIF_BYTES), 'image/gif'),
            'pharmacist_cert_file': ('cert.gif', BytesIO(GIF_BYTES), 'image/gif'),
        }
        submit_resp = self.opener.post(f'{self.base_url()}{form_url}', data=payload, files=files)
        self.assertEqual(submit_resp.status_code, 200)
        self.assertIn(b'Documents Successfully Submitted!', submit_resp.content)
        self.assertIn(b'pharma-success-page', submit_resp.content)
        self.assertIn(cust.reference.encode(), submit_resp.content)
        self.assertIn(b'Documents Received (Under Review)', submit_resp.content)
        self.assertIn(b'Submitted Answers to Qualification Questions:', submit_resp.content)
        self.assertIn(b'Ambient, Cold 2-8C', submit_resp.content)

        self.assertEqual(cust.state, 'documents_received')
        self.assertEqual(q_single.answer, 'Retail')
        self.assertEqual(q_multi.answer, 'Ambient, Cold 2-8C')
        self.assertEqual(q_short.answer, 'South')
        self.assertEqual(q_long.answer, 'GDP ready')
        self.assertEqual(q_num.answer, '4')
        self.assertEqual(q_date.answer, future_str)
        self.assertEqual(q_dt.answer, f'{future_str} 10:30:00')
        self.assertEqual(q_scale.answer, '5')
        self.assertEqual(q_matrix.answer, 'Fridge A: OK\nSensor B: Issue')

