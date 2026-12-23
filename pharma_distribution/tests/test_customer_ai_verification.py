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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
"""Unit tests for AI Customer Registration analysis button, progress bar, and findings wizard."""
import io
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools.binary import BinaryBytes


def _sample_cert_png():
    img = Image.new('RGB', (220, 140), color=(250, 250, 250))
    draw = ImageDraw.Draw(img)
    draw.rectangle([8, 8, 212, 132], outline=(0, 80, 90), width=3)
    draw.line([20, 35, 200, 35], fill=(0, 80, 90), width=2)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return BinaryBytes(buf.getvalue())


@tagged('post_install', '-at_install')
class TestCustomerAiVerification(TransactionCase):
    """Verify Customer Registration AI verification workflow and wizard popup."""

    def setUp(self):
        super().setUp()
        self.icp = self.env['ir.config_parameter'].sudo()
        self.icp.set_bool('pharma_distribution.ai_verification_enabled', True)
        self.icp.set_str('pharma_distribution.ai_api_key', 'sk-test-customer-ai')
        self.icp.set_int('pharma_distribution.ai_min_expiry_days', 30)

        today = fields.Date.context_today(self)
        cert_bin = _sample_cert_png()
        self.customer = self.env['customer'].create({
            'name': 'GreenCare Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'greencare@pharmacy.example',
            'pharmacy_license_no': 'DL-20/21-9001',
            'pharmacy_license_file': cert_bin,
            'pharmacy_license_filename': 'drug_license.png',
            'pharmacy_license_expiry': today + timedelta(days=180),
            'pharmacist_name': 'Dr. Priya Nair',
            'pharmacist_reg_no': 'SPC/4455',
            'pharmacist_cert_file': cert_bin,
            'pharmacist_cert_filename': 'pharmacist_cert.png',
            'pharmacist_cert_expiry': today + timedelta(days=200),
            'question_ids': [(0, 0, {
                'title': 'Do you maintain temperature logs for 2-8C stock?',
                'question_type': 'simple_choice',
                'is_required': True,
                'suggested_answer_ids': [(0, 0, {'value': 'Yes'}), (0, 0, {'value': 'No'})],
            })],
        })

    def test_01_stage_restriction_and_wizard_flow(self):
        """Analyse with AI runs only in Approval Pending, saves probability, and opens wizard."""
        # Blocked in Draft
        self.assertEqual(self.customer.state, 'draft')
        self.assertTrue(self.customer.ai_verification_enabled)
        with self.assertRaises(UserError):
            self.customer.action_analyze_with_ai()

        # Blocked in Waiting for Customer Action
        self.customer.action_send_request()
        self.assertEqual(self.customer.state, 'request_sent')
        with self.assertRaises(UserError):
            self.customer.action_analyze_with_ai()

        # Opening wizard before running analysis must inform the user cleanly
        with self.assertRaises(UserError):
            self.customer.action_open_ai_analysis_wizard()

        # Simulate submission into Approval Pending
        today = fields.Date.context_today(self)
        cert_bin = _sample_cert_png()
        for doc in self.customer.document_criterion_ids:
            doc.write({
                'document_number': 'DOC-9001',
                'document_file': cert_bin,
                'document_filename': f'{doc.name}.png',
                'expiry_date': today + timedelta(days=180),
            })
        self.customer.question_ids[0].write({'answer': 'Yes'})
        self.customer.action_receive_documents()
        self.assertEqual(self.customer.state, 'documents_received')

        ai_payload_json = {
            'passing_probability': 84,
            'verdict': 'high_pass',
            'summary': 'All compliance questions are answered and drug license images match.',
            'findings': [
                {
                    'category': 'questions',
                    'status': 'pass',
                    'point_title': 'Cold storage temperature logs',
                    'details': 'Customer answered Yes to temperature monitoring compliance.',
                },
                {
                    'category': 'documents',
                    'status': 'pass',
                    'point_title': 'Retail Drug License (Form 20/21)',
                    'details': 'License DL-20/21-9001 uploaded and visually verified.',
                },
                {
                    'category': 'expiry',
                    'status': 'pass',
                    'point_title': 'License Validity Dates',
                    'details': 'All licenses remain valid for 180+ days (> 30-day threshold).',
                },
                {
                    'category': 'scoring',
                    'status': 'pass',
                    'point_title': 'Passing Probability Basis',
                    'details': '84% reflects complete documentation with minor manual verification pending.',
                },
            ],
        }
        mock_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {'choices': [{'message': {'content': json.dumps(ai_payload_json)}}]},
        )

        # Enter optional GST number without GST file (req_gst is False) -> must NOT become a missing required doc
        self.customer.gst_number = '32ABCDE1234F1Z5'
        payload = self.customer._prepare_ai_verification_payload()
        self.assertEqual(payload['metadata']['gst_number'], '32ABCDE1234F1Z5')
        self.assertNotIn('GST Registration Certificate', [d['label'] for d in payload['documents']])

        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=mock_resp,
        ) as mock_post:
            self.customer.action_analyze_with_ai()

        self.assertTrue(mock_post.called)
        self.assertEqual(self.customer.ai_passing_probability, 84.0)
        self.assertEqual(self.customer.ai_verdict, 'high_pass')
        self.assertEqual(self.customer.ai_provider_label, 'OpenAI')
        self.assertTrue(self.customer.ai_analyzed_at)

        # Clicking progress bar opens AI Analysis Details popup wizard
        action = self.customer.action_open_ai_analysis_wizard()
        self.assertEqual(action['res_model'], 'pharma.ai.analysis.wizard')
        self.assertEqual(action['target'], 'new')
        self.assertTrue(action.get('views'))
        self.assertEqual(action['views'][0][1], 'form')
        wizard = self.env['pharma.ai.analysis.wizard'].browse(action['res_id'])
        self.assertEqual(wizard.passing_probability, 84.0)
        self.assertEqual(wizard.verdict, 'high_pass')
        self.assertEqual(len(wizard.finding_ids), 4)
        self.assertEqual(len(wizard.question_finding_ids), 1)
        self.assertEqual(len(wizard.document_finding_ids), 1)
        self.assertEqual(len(wizard.expiry_finding_ids), 1)
        self.assertEqual(wizard.finding_ids[0].point_title, 'Cold storage temperature logs')

        # Existing approval workflow still works cleanly; reset to draft clears AI analysis
        self.customer.action_approve()
        self.assertEqual(self.customer.state, 'approved')
        with self.assertRaises(UserError):
            self.customer.action_analyze_with_ai()

        self.customer.action_reset_draft()
        self.assertFalse(self.customer.ai_analyzed_at)
        self.assertEqual(self.customer.ai_passing_probability, 0.0)

