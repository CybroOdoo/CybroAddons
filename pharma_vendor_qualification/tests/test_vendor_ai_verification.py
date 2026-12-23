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
"""Unit tests for AI Vendor Qualification verification in Documents Received and Audit Scheduled."""
import io
import json
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image, ImageDraw
from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .common import PharmaVendorCommon


def _sample_gmp_png():
    img = Image.new('RGB', (200, 140), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)
    draw.rectangle([10, 10, 190, 130], outline=(10, 100, 70), width=3)
    draw.line([20, 50, 180, 50], fill=(10, 100, 70), width=2)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return BinaryBytes(buf.getvalue())


@tagged('post_install', '-at_install')
class TestVendorAiVerification(PharmaVendorCommon):
    """Verify Vendor Qualification AI analysis button, stage gates, permissions, and wizard."""

    def setUp(self):
        super().setUp()
        self.icp = self.env['ir.config_parameter'].sudo()
        self.icp.set_bool('pharma_distribution.ai_verification_enabled', True)
        self.icp.set_str('pharma_distribution.ai_api_key', 'AIzaVendorGeminiKey123')
        self.icp.set_int('pharma_distribution.ai_min_expiry_days', 30)
        self.readonly_user = self.env['res.users'].create({
            'name': 'Read Only Pharma User',
            'login': 'pharma_ro_ai_test',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('pharmaceutical_base.group_pharma_user').id,
            ])],
        })

    def test_01_stage_gates_both_stages_and_wizard(self):
        """AI analysis runs in Documents Received & Audit Scheduled, fails in other stages, and opens wizard."""
        qual = self.create_qualification()
        qual.write({'gmp_certificate': _sample_gmp_png(), 'gmp_certificate_filename': 'gmp_cert.png'})
        self.assertTrue(qual.ai_verification_enabled)

        # Blocked in Draft & Questionnaire Sent
        with self.assertRaises(UserError):
            qual.with_user(self.operator).action_analyze_with_ai()
        qual.action_send_questionnaire()
        with self.assertRaises(UserError):
            qual.with_user(self.operator).action_analyze_with_ai()

        # Simulate vendor portal submission answers with elevated sudo (as portal controller does)
        qual.action_receive_documents()
        for resp in qual.response_ids:
            if resp.answer_type == 'yes_no':
                resp.sudo().answer_yes_no = 'yes'
            elif resp.answer_type == 'text':
                resp.sudo().answer_text = 'ISO 9001 certified site'
            elif resp.answer_type == 'number':
                resp.sudo().answer_number = -12.0
            elif resp.answer_type == 'file':
                resp.sudo().write({'answer_file': _sample_gmp_png(), 'answer_file_filename': 'audit_report.png'})

        # Basic read-only user cannot invoke AI analysis
        with self.assertRaises(AccessError):
            qual.with_user(self.readonly_user).action_analyze_with_ai()

        risky_json = {
            'passing_probability': 38,
            'verdict': 'high_risk',
            'summary': 'Numeric response contains impossible negative observation count (-12).',
            'findings': [
                {
                    'category': 'questions',
                    'status': 'fail',
                    'point_title': 'Negative observation count',
                    'details': 'Vendor entered -12.0 for a count field, which is invalid.',
                },
                {
                    'category': 'documents',
                    'status': 'pass',
                    'point_title': 'GMP Certificate & uploaded file',
                    'details': 'Files appear readable and properly formatted.',
                },
            ],
        }
        mock_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {'candidates': [{'content': {'parts': [{'text': json.dumps(risky_json)}]}}]},
        )

        # Stage 1: Operator can analyze in Documents Received
        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=mock_resp,
        ):
            qual.with_user(self.operator).action_analyze_with_ai()

        self.assertEqual(qual.ai_passing_probability, 38.0)
        self.assertEqual(qual.ai_verdict, 'high_risk')
        self.assertEqual(qual.ai_provider_label, 'Google Gemini')

        action = qual.with_user(self.qa_user).action_open_ai_analysis_wizard()
        self.assertEqual(action['res_model'], 'pharma.ai.analysis.wizard')
        self.assertTrue(action.get('views'))
        self.assertEqual(action['views'][0][1], 'form')
        wiz = self.env['pharma.ai.analysis.wizard'].browse(action['res_id'])
        self.assertEqual(wiz.passing_probability, 38.0)
        self.assertEqual(len(wiz.finding_ids), 4)
        self.assertEqual(len(wiz.question_finding_ids), 1)
        self.assertEqual(len(wiz.document_finding_ids), 1)
        self.assertEqual(len(wiz.expiry_finding_ids), 1)

        # Stage 2: Schedule Audit -> QA can re-run AI analysis in Audit Scheduled
        qual.audit_date = fields.Date.today()
        qual.action_schedule_audit()
        self.assertEqual(qual.status, 'audit_scheduled')

        passing_json = {
            'passing_probability': 91,
            'verdict': 'high_pass',
            'summary': 'Updated answers and GMP certificate satisfy qualification criteria.',
            'findings': [
                {'category': 'scoring', 'status': 'pass', 'point_title': 'Overall score', 'details': 'High compliance.'},
            ],
        }
        mock_pass_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {'candidates': [{'content': {'parts': [{'text': json.dumps(passing_json)}]}}]},
        )
        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=mock_pass_resp,
        ):
            qual.with_user(self.qa_user).action_analyze_with_ai()
        self.assertEqual(qual.ai_passing_probability, 91.0)
        self.assertEqual(qual.ai_verdict, 'high_pass')

        # Existing workflow stays intact; Reset to Draft clears AI analysis on new copy
        qual.with_user(self.qa_user).audit_score = 90.0
        qual.with_user(self.qa_user).action_approve()
        self.assertEqual(qual.status, 'approved')
        with self.assertRaises(UserError):
            qual.with_user(self.qa_user).action_analyze_with_ai()

        reset_action = qual.with_user(self.qa_user).action_reset_draft()
        new_qual = self.env['pharma.vendor.qualification'].browse(reset_action['res_id'])
        self.assertEqual(new_qual.ai_passing_probability, 0.0)
        self.assertFalse(new_qual.ai_analyzed_at)

