# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
"""Unit tests for shared AI verification service, file inspection, and provider calls."""
import base64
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


def _make_sample_png_b64(width=240, height=160, blank=False):
    img = Image.new('RGB', (width, height), color=(255, 255, 255))
    if not blank:
        draw = ImageDraw.Draw(img)
        draw.rectangle([10, 10, width - 10, height - 10], outline=(10, 60, 120), width=4)
        draw.line([20, 40, width - 20, 40], fill=(20, 90, 40), width=3)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode('ascii')


def _make_text_pdf_b64(lines):
    """Build a minimal uncompressed single-page PDF containing the given text lines."""
    escaped = [
        line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        for line in lines
    ]
    ops = ['BT', '/F1 12 Tf', '50 750 Td']
    for idx, line in enumerate(escaped):
        if idx > 0:
            ops.append('0 -18 Td')
        ops.append(f'({line}) Tj')
    ops.append('ET')
    stream_bytes = '\n'.join(ops).encode('latin-1', errors='replace')
    objects = [
        b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
        b'2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
        b'3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n',
        (
            f'4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n'.encode('ascii')
            + stream_bytes
            + b'\nendstream\nendobj\n'
        ),
        b'5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
    ]
    pdf = bytearray(b'%PDF-1.4\n')
    offsets = []
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode('ascii'))
    for off in offsets:
        pdf.extend(f'{off:010d} 00000 n \n'.encode('ascii'))
    pdf.extend(
        f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode('ascii')
    )
    return base64.b64encode(bytes(pdf)).decode('ascii')


@tagged('post_install', '-at_install')
class TestAiVerificationService(TransactionCase):
    """Test document inspection helpers and provider routing in pharma.ai.verification.service."""

    def test_01_document_extraction_and_anomaly_flags(self):
        """Blank images, extension mismatches, screenshot names, and expiry risks are flagged cleanly."""
        service = self.env['pharma.ai.verification.service']
        today = fields.Date.context_today(self)

        # Valid certificate-like image with future date beyond 30 days
        good_png = _make_sample_png_b64(240, 160, blank=False)
        good_info = service.extract_document_payload(
            good_png,
            'retail_drug_license.png',
            label='Retail Drug License',
            entered_number='DL-100',
            entered_expiry=today + timedelta(days=90),
            is_required=True,
            today=today,
            min_expiry_days=30,
        )
        self.assertTrue(good_info['uploaded'])
        self.assertEqual(good_info['file_kind'], 'image')
        self.assertEqual(good_info['expiry_status'], 'valid')
        self.assertTrue(good_info['images_b64'])
        self.assertFalse(good_info['precheck_flags'])

        # Blank image + screenshot filename + expiring soon
        blank_png = _make_sample_png_b64(120, 120, blank=True)
        bad_info = service.extract_document_payload(
            blank_png,
            'Screenshot from desktop.png',
            label='GMP Certificate',
            entered_expiry=today + timedelta(days=5),
            is_required=True,
            today=today,
            min_expiry_days=30,
        )
        self.assertEqual(bad_info['expiry_status'], 'expiring_soon')
        joined_flags = ' '.join(bad_info['precheck_flags']).lower()
        self.assertIn('blank', joined_flags)
        self.assertIn('screenshot', joined_flags)
        self.assertIn('5 day', joined_flags)

        # Plain text renamed to .pdf
        fake_pdf = base64.b64encode(b'not really a pdf document').decode('ascii')
        mismatch_info = service.extract_document_payload(
            fake_pdf,
            'fake_license.pdf',
            label='Trade License',
            entered_expiry=today - timedelta(days=1),
            is_required=True,
            today=today,
            min_expiry_days=30,
        )
        self.assertEqual(mismatch_info['expiry_status'], 'expired')
        mismatch_flags = ' '.join(mismatch_info['precheck_flags']).lower()
        self.assertIn('valid pdf header', mismatch_flags)
        self.assertIn('expired', mismatch_flags)

    def test_02_analyze_payload_providers_and_guardrails(self):
        """AI analysis handles disabled settings, markdown JSON cleanup, and multi-provider formats."""
        service = self.env['pharma.ai.verification.service']
        icp = self.env['ir.config_parameter'].sudo()
        today = fields.Date.context_today(self)

        icp.set_param('pharma_distribution.ai_verification_enabled', str(False))
        with self.assertRaises(UserError):
            service.analyze_payload({'record_kind': 'Test', 'documents': [], 'questions': []})

        icp.set_param('pharma_distribution.ai_verification_enabled', str(True))
        icp.set_param('pharma_distribution.ai_min_expiry_days', str(30))

        payload = {
            'record_kind': 'Customer Registration',
            'reference': 'PCR/TEST/01',
            'entity_name': 'Alpha Pharmacy',
            'stage_label': 'Approval Pending',
            'metadata': {},
            'questions': [{'question': 'Cold chain active?', 'customer_answer': 'Yes', 'mandatory': True}],
            'documents': [
                service.extract_document_payload(
                    _make_sample_png_b64(),
                    'license.png',
                    label='Retail Drug License',
                    entered_expiry=today + timedelta(days=120),
                    is_required=True,
                    today=today,
                ),
            ],
            'additional_expiries': [],
        }

        openai_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {
                'choices': [{'message': {'content': json.dumps({
                    'passing_probability': 88,
                    'verdict': 'high_pass',
                    'summary': 'All compliance answers and documents look consistent.',
                    'findings': [
                        {'category': 'questions', 'status': 'pass', 'point_title': 'Cold chain', 'details': 'Answered Yes.'},
                        {'category': 'documents', 'status': 'pass', 'point_title': 'License file', 'details': 'Image looks valid.'},
                    ],
                })}}]
            },
        )
        gemini_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {
                'candidates': [{'content': {'parts': [{'text': '```json\n{"passing_probability": 62, "verdict": "review", "summary": "Needs audit.", "findings": []}\n```'}]}}]
            },
        )
        claude_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {
                'content': [{'type': 'text', 'text': '{"passing_probability": 30, "verdict": "high_risk", "summary": "Suspicious upload.", "findings": []}'}]
            },
        )

        for key, mock_resp, exp_provider, exp_prob, exp_verdict in (
            ('sk-openai-demo', openai_resp, 'OpenAI', 88.0, 'high_pass'),
            ('AIzaGeminiDemoKey', gemini_resp, 'Google Gemini', 62.0, 'review'),
            ('AQ.AbGeminiDemoKey', gemini_resp, 'Google Gemini', 62.0, 'review'),
            ('sk-ant-claude-demo', claude_resp, 'Anthropic Claude', 30.0, 'high_risk'),
        ):
            icp.set_param('pharma_distribution.ai_api_key', str(key))
            with patch(
                'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
                return_value=mock_resp,
            ):
                res = service.analyze_payload(payload)
            self.assertEqual(res['provider_label'], exp_provider)
            self.assertEqual(res['passing_probability'], exp_prob)
            self.assertEqual(res['verdict'], exp_verdict)
            # Normalized findings always ensure all 4 area tabs have at least one finding
            self.assertEqual({f['category'] for f in res['findings']}, {'questions', 'documents', 'expiry', 'scoring'})

    def test_03_live_model_sync_selected_model_and_forensics(self):
        """Model sync parses live endpoints, selected model is dispatched, and EXIF software is flagged."""
        service = self.env['pharma.ai.verification.service']
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_param('pharma_distribution.ai_verification_enabled', str(True))
        icp.set_param('pharma_distribution.ai_api_key', str('sk-openai-model-test'))

        openai_models_json = {
            'data': [
                {'id': 'text-embedding-3-small'},
                {'id': 'whisper-1'},
                {'id': 'gpt-4o'},
                {'id': 'gpt-4o-mini'},
            ]
        }
        recs, default_rec = service.sync_provider_models('openai', openai_models_json)
        self.assertEqual(set(recs.mapped('model_code')), {'gpt-4o', 'gpt-4o-mini'})
        self.assertTrue(default_rec)

        selected = recs.filtered(lambda r: r.model_code == 'gpt-4o')
        icp.set_param('pharma_distribution.ai_model_id', str(selected.id))
        icp.set_param('pharma_distribution.ai_model', str('gpt-4o'))

        gemini_models_json = {
            'models': [
                {'name': 'models/embedding-001', 'supportedGenerationMethods': ['embedContent']},
                {'name': 'models/gemini-2.5-flash', 'displayName': 'Gemini 2.5 Flash', 'supportedGenerationMethods': ['generateContent']},
            ]
        }
        g_recs, g_def = service.sync_provider_models('gemini', gemini_models_json)
        self.assertEqual(g_def.model_code, 'gemini-2.5-flash')
        self.assertEqual(len(g_recs), 1)

        # EXIF software forensic check catches editing tools cleanly
        img = Image.new('RGB', (200, 140), color=(255, 255, 255))
        ImageDraw.Draw(img).rectangle([10, 10, 190, 130], outline=(0, 0, 0), width=3)
        exif = img.getexif()
        exif[305] = 'Adobe Photoshop CC'
        buf = io.BytesIO()
        img.save(buf, format='PNG', exif=exif.tobytes())
        edited_b64 = base64.b64encode(buf.getvalue()).decode('ascii')

        forensic_info = service.extract_document_payload(edited_b64, 'certificate.png', label='Drug License')
        self.assertIn('photoshop', ' '.join(forensic_info['precheck_flags']).lower())

        mock_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {'choices': [{'message': {'content': json.dumps({
                'passing_probability': 85,
                'verdict': 'high_pass',
                'summary': 'Checked using selected model.',
                'findings': [],
            })}}]},
        )
        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=mock_resp,
        ) as mock_post:
            res = service.analyze_payload({'record_kind': 'Test', 'questions': [], 'documents': [forensic_info]})
        self.assertEqual(mock_post.call_args.kwargs['json']['model'], 'gpt-4o')
        self.assertEqual(res['provider_label'], 'OpenAI (gpt-4o)')

    def test_04_in_doc_specimen_unrelated_text_and_guardrails(self):
        """In-document specimen/placeholder text and unrelated content are flagged and strictly guarded."""
        service = self.env['pharma.ai.verification.service']
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_param('pharma_distribution.ai_verification_enabled', str(True))
        icp.set_param('pharma_distribution.ai_api_key', str('sk-openai-forensics-test'))
        icp.set_param('pharma_distribution.ai_model', str('gpt-4.1'))

        # 1. Mixed-case in-document specimen & empty photo placeholder with clean filename
        specimen_pdf_b64 = _make_text_pdf_b64([
            'STATE PHARMACY COUNCIL REGISTRATION CERTIFICATE',
            'SaMpLe SpEcImEn - for testing purposes only',
            'not for official use | Test Only | Dummy | Mock',
            'Attested Registrant Photograph',
        ])
        specimen_info = service.extract_document_payload(
            specimen_pdf_b64,
            'council_certificate.pdf',
            label='Pharmacist Registration Certificate',
        )
        self.assertEqual(specimen_info['file_kind'], 'pdf')
        self.assertTrue(specimen_info['specimen_flags'])
        joined_spec = ' '.join(specimen_info['specimen_flags']).lower()
        for expected in (
            'sample specimen',
            'for testing purposes only',
            'not for official use',
            'test only',
            'dummy',
            'mock',
            'attested registrant photograph',
        ):
            self.assertIn(expected, joined_spec)
        self.assertTrue(any('non-official/specimen wording' in f for f in specimen_info['precheck_flags']))

        # 2. Prompt includes real pharma standard benchmarking & hard-fail rules
        prompt, _ = service._build_verification_prompt(
            {'record_kind': 'Customer Registration', 'questions': [], 'documents': [specimen_info]},
            service.get_ai_config(),
        )
        self.assertIn('Benchmark Against Authentic Real-World Pharmaceutical Licenses', prompt)
        self.assertIn('STRICT HARD-FAIL RULES', prompt)

        # 3. Deterministic guardrail caps score & blocks false-pass even if LLM over-optimistically returns 92%
        over_optimistic_resp = SimpleNamespace(
            status_code=200,
            text='',
            json=lambda: {'choices': [{'message': {'content': json.dumps({
                'passing_probability': 92,
                'verdict': 'high_pass',
                'summary': 'Documents look fine.',
                'findings': [
                    {
                        'category': 'documents',
                        'status': 'pass',
                        'point_title': 'Documents Valid',
                        'details': 'All uploaded documents appear authentic and valid.',
                    },
                ],
            })}}]},
        )
        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=over_optimistic_resp,
        ):
            res_spec = service.analyze_payload({
                'record_kind': 'Customer Registration',
                'questions': [{'question': 'Qualified Pharmacist Name?', 'answer': 'Dr. Priya Nair', 'is_required': True}],
                'documents': [specimen_info],
            })
        self.assertLessEqual(res_spec['passing_probability'], 35.0)
        self.assertEqual(res_spec['verdict'], 'high_risk')
        self.assertIn('Automated compliance guardrail flagged', res_spec['summary'])
        doc_rows = [f for f in res_spec['findings'] if f['category'] == 'documents']
        self.assertTrue(any(f['status'] == 'fail' for f in doc_rows))
        self.assertFalse(any(f['status'] == 'pass' and 'all uploaded documents' in f['details'].lower() for f in doc_rows))

        # 4. Unrelated text detection (explicit off-topic phrase & non-pharma prose >= 80 chars)
        recipe_pdf_b64 = _make_text_pdf_b64([
            'Chocolate cake Recipe with sugar, butter, flour, and cocoa ingredients for kitchen baking.',
        ])
        recipe_info = service.extract_document_payload(
            recipe_pdf_b64,
            'drug_licence.pdf',
            label='Retail Drug Licence',
        )
        self.assertTrue(recipe_info['unrelated_flags'])
        self.assertIn('unrelated/placeholder text', ' '.join(recipe_info['unrelated_flags']).lower())

        offtopic_pdf_b64 = _make_text_pdf_b64([
            'Today the weather outside is sunny and pleasant with gentle breezes across the mountain valley and quiet coastal beaches all afternoon.',
        ])
        offtopic_info = service.extract_document_payload(
            offtopic_pdf_b64,
            'premises_proof.pdf',
            label='Business Premises Address Proof',
        )
        self.assertTrue(offtopic_info['unrelated_flags'])
        self.assertIn('unrelated to pharmaceutical', ' '.join(offtopic_info['unrelated_flags']).lower())

        with patch(
            'odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post',
            return_value=over_optimistic_resp,
        ):
            res_unrel = service.analyze_payload({
                'record_kind': 'Customer Registration',
                'questions': [],
                'documents': [offtopic_info],
            })
        self.assertLessEqual(res_unrel['passing_probability'], 65.0)
        self.assertEqual(res_unrel['verdict'], 'review')
        self.assertTrue(any(f['category'] == 'documents' and f['status'] == 'warning' for f in res_unrel['findings']))

        # 5. Genuine-style pharma text triggers neither specimen nor unrelated flags
        clean_pharma_pdf_b64 = _make_text_pdf_b64([
            'CDSCO State Drug Control Department Form 20 Retail Pharmacy Drug Licence',
            'Registration No DL-20-998877 valid until 2029-12-31 for Meridian Pharmacy Premises.',
        ])
        clean_info = service.extract_document_payload(
            clean_pharma_pdf_b64,
            'form20_licence.pdf',
            label='Retail Drug Licence',
        )
        self.assertFalse(clean_info['specimen_flags'])
        self.assertFalse(clean_info['unrelated_flags'])

    def test_05_unsupported_and_legacy_models_filtered_and_deactivated(self):
        """Unsupported, legacy, and dated snapshot models are excluded and stale records deactivated."""
        service = self.env['pharma.ai.verification.service']
        AiModel = self.env['pharma.ai.model'].sudo()

        # Pre-seed legacy/unsupported records as active (simulating prior sync before tighter filter)
        legacy_recs = AiModel.create([
            {'name': 'gpt-3.5-turbo', 'model_code': 'gpt-3.5-turbo', 'provider': 'openai'},
            {'name': 'o1-mini', 'model_code': 'o1-mini', 'provider': 'openai'},
            {'name': 'gpt-4o-2024-08-06', 'model_code': 'gpt-4o-2024-08-06', 'provider': 'openai'},
        ])
        self.assertTrue(all(legacy_recs.mapped('active')))

        openai_mixed = {
            'data': [
                {'id': 'gpt-3.5-turbo'},
                {'id': 'gpt-4'},
                {'id': 'gpt-4-0613'},
                {'id': 'gpt-4-turbo-preview'},
                {'id': 'gpt-4-turbo'},
                {'id': 'gpt-4o-2024-08-06'},
                {'id': 'gpt-4.1-2025-04-14'},
                {'id': 'gpt-4o-realtime-preview'},
                {'id': 'gpt-5-codex'},
                {'id': 'o1-mini'},
                {'id': 'o3-deep-research'},
                {'id': 'o4-mini'},
                {'id': 'chatgpt-4o-latest'},
                {'id': 'gpt-4.1'},
                {'id': 'gpt-4.1-mini'},
                {'id': 'gpt-4o'},
                {'id': 'gpt-4o-mini'},
            ]
        }
        active_openai, default_openai = service.sync_provider_models('openai', openai_mixed)
        self.assertEqual(
            set(active_openai.mapped('model_code')),
            {'gpt-4-turbo', 'gpt-4.1', 'gpt-4.1-mini', 'gpt-4o', 'gpt-4o-mini'},
        )
        self.assertIn(default_openai.model_code, {'gpt-4.1', 'gpt-4.1-mini', 'gpt-4o', 'gpt-4o-mini'})
        legacy_recs.invalidate_recordset(['active'])
        self.assertEqual(legacy_recs.mapped('active'), [False, False, False])

        gemini_mixed = {
            'models': [
                {'name': 'models/gemini-1.5-pro', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-pro', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-flash-tts', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-flash-image', 'displayName': 'Nano Banana', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-3.5-transcribe', 'displayName': 'Gemini 3.5 Transcribe', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.0-flash-001', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-flash-preview-04-17', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-flash', 'displayName': 'Gemini 2.5 Flash', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-pro', 'displayName': 'Gemini 2.5 Pro', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-3.5-flash', 'displayName': 'Gemini 3.5 Flash', 'supportedGenerationMethods': ['generateContent']},
            ]
        }
        active_gemini, default_gemini = service.sync_provider_models('gemini', gemini_mixed)
        self.assertEqual(set(active_gemini.mapped('model_code')), {'gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-3.5-flash'})
        self.assertEqual(default_gemini.model_code, 'gemini-3.5-flash')


