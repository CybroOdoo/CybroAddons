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
"""Unit tests for shared vendor-neutral AI customer & vendor verification settings."""
from types import SimpleNamespace
from unittest.mock import patch

import requests
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestPharmaAiSettings(TransactionCase):
    """Verify AI settings visibility in Settings view, persistence, detection, and model sync."""

    def test_01_ai_settings_view_defaults_and_persistence(self):
        """AI settings appear in base Settings form, default cleanly, and persist parameters."""
        Settings = self.env['res.config.settings']
        icp = self.env['ir.config_parameter'].sudo()

        arch = Settings.with_context(module='pharmaceutical_base').get_view(view_type='form')['arch']
        for expected in (
            'pharma_ai_verification_enabled',
            'pharma_ai_api_key',
            'pharma_ai_model_id',
            'action_test_ai_connection',
            'pharma_ai_min_expiry_days',
        ):
            self.assertIn(expected, arch)

        defaults = Settings.default_get([
            'pharma_ai_verification_enabled',
            'pharma_ai_min_expiry_days',
        ])
        self.assertFalse(defaults['pharma_ai_verification_enabled'])
        self.assertEqual(defaults['pharma_ai_min_expiry_days'], 30)

        # Enabling without API key must fail validation
        no_key = Settings.create({'pharma_ai_verification_enabled': True, 'pharma_ai_api_key': '   '})
        with self.assertRaises(ValidationError):
            no_key.execute()

        # Negative minimum validity days must fail validation
        neg_days = Settings.create({
            'pharma_ai_verification_enabled': True,
            'pharma_ai_api_key': 'sk-test-valid',
            'pharma_ai_min_expiry_days': -1,
        })
        with self.assertRaises(ValidationError):
            neg_days.execute()

        # Saving valid settings persists into ir.config_parameter
        valid = Settings.create({
            'pharma_ai_verification_enabled': True,
            'pharma_ai_api_key': '  AIzaSyDemoGeminiKey123  ',
            'pharma_ai_min_expiry_days': 45,
        })
        valid.execute()

        self.assertTrue((icp.get_param('pharma_distribution.ai_verification_enabled') in ("True", "1", True)))
        self.assertEqual((icp.get_param('pharma_distribution.ai_api_key') or ""), 'AIzaSyDemoGeminiKey123')
        self.assertEqual(int(icp.get_param('pharma_distribution.ai_min_expiry_days') or 0), 45)

    def test_02_provider_auto_detection_and_test_connection(self):
        """Test Connection auto-detects OpenAI, OpenRouter, Gemini, Claude, Groq, and xAI cleanly."""
        Settings = self.env['res.config.settings']

        empty_cfg = Settings.create({'pharma_ai_verification_enabled': True, 'pharma_ai_api_key': False})
        with self.assertRaises(UserError):
            empty_cfg.action_test_ai_connection()

        unknown_cfg = Settings.create({'pharma_ai_verification_enabled': True, 'pharma_ai_api_key': 'abc123'})
        with self.assertRaisesRegex(UserError, 'Could not auto-detect an AI provider'):
            unknown_cfg.action_test_ai_connection()

        cases = [
            (
                'sk-test-openai',
                'OpenAI',
                'https://api.openai.com/v1/models',
                {'Authorization': 'Bearer sk-test-openai'},
            ),
            (
                'sk-or-v1-demo',
                'OpenRouter',
                'https://openrouter.ai/api/v1/models',
                {'Authorization': 'Bearer sk-or-v1-demo'},
            ),
            (
                'AIzaSyDemoKey',
                'Google Gemini',
                'https://generativelanguage.googleapis.com/v1beta/models',
                {'x-goog-api-key': 'AIzaSyDemoKey'},
            ),
            (
                'AQ.AbDemoGeminiKey123',
                'Google Gemini',
                'https://generativelanguage.googleapis.com/v1beta/models',
                {'x-goog-api-key': 'AQ.AbDemoGeminiKey123'},
            ),
            (
                'sk-proj-openaiDemoKey',
                'OpenAI',
                'https://api.openai.com/v1/models',
                {'Authorization': 'Bearer sk-proj-openaiDemoKey'},
            ),
            (
                'sk-ant-api03-demo',
                'Anthropic Claude',
                'https://api.anthropic.com/v1/models',
                {'x-api-key': 'sk-ant-api03-demo', 'anthropic-version': '2023-06-01'},
            ),
            (
                'gsk_demoGroqKey',
                'Groq',
                'https://api.groq.com/openai/v1/models',
                {'Authorization': 'Bearer gsk_demoGroqKey'},
            ),
            (
                'xai-demoKey',
                'xAI Grok',
                'https://api.x.ai/v1/models',
                {'Authorization': 'Bearer xai-demoKey'},
            ),
        ]

        for api_key, label, expected_url, expected_headers in cases:
            cfg = Settings.create({
                'pharma_ai_verification_enabled': True,
                'pharma_ai_api_key': api_key,
            })
            with patch('odoo.addons.pharmaceutical_base.models.res_config_settings.requests.get') as mock_get:
                mock_get.return_value = SimpleNamespace(status_code=200, text='{}', json=lambda: {'data': []})
                res = cfg.action_test_ai_connection()
                self.assertEqual(res.get('tag'), 'display_notification')
                self.assertEqual(res['params']['type'], 'success')
                self.assertIn(label, res['params']['message'])
                mock_get.assert_called_once_with(expected_url, headers=expected_headers, timeout=10)

        err_cfg = Settings.create({'pharma_ai_verification_enabled': True, 'pharma_ai_api_key': 'sk-bad'})
        with patch('odoo.addons.pharmaceutical_base.models.res_config_settings.requests.get') as mock_get:
            mock_get.return_value = SimpleNamespace(
                status_code=401,
                text='Unauthorized',
                json=lambda: {'error': {'message': 'Incorrect API key provided'}},
            )
            with self.assertRaisesRegex(UserError, 'OpenAI connection failed'):
                err_cfg.action_test_ai_connection()

        with patch(
            'odoo.addons.pharmaceutical_base.models.res_config_settings.requests.get',
            side_effect=requests.ConnectionError('network down'),
        ):
            with self.assertRaisesRegex(UserError, 'Could not reach OpenAI API'):
                err_cfg.action_test_ai_connection()

    def test_03_dynamic_ai_model_selection_persistence(self):
        """Test Connection populates pharma.ai.model dynamically and Settings persists selected model."""
        Settings = self.env['res.config.settings']
        icp = self.env['ir.config_parameter'].sudo()

        cfg = Settings.create({
            'pharma_ai_verification_enabled': True,
            'pharma_ai_api_key': 'sk-openai-dynamic-key',
        })
        self.assertEqual(cfg.pharma_ai_provider, 'openai')

        live_models = {
            'data': [
                {'id': 'gpt-3.5-turbo'},
                {'id': 'gpt-4o-2024-08-06'},
                {'id': 'gpt-5'},
                {'id': 'gpt-4o-mini'},
                {'id': 'gpt-4o'},
                {'id': 'dall-e-3'},
            ]
        }
        # Pre-seed an old snapshot selection to verify Test Connection switches away from it cleanly
        old_snapshot = self.env['pharma.ai.model'].sudo().create({
            'name': 'gpt-4o-2024-08-06',
            'model_code': 'gpt-4o-2024-08-06',
            'provider': 'openai',
        })
        cfg.pharma_ai_model_id = old_snapshot

        def _fake_openai_probe(url, headers=None, json=None, timeout=6):
            model = (json or {}).get('model', '')
            if model == 'gpt-5':
                return SimpleNamespace(status_code=400, text='Unsupported temperature parameter')
            return SimpleNamespace(status_code=200, text='{"ok": true}')

        with patch('odoo.addons.pharmaceutical_base.models.res_config_settings.requests.get') as mock_get, \
                patch('odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post', side_effect=_fake_openai_probe):
            mock_get.return_value = SimpleNamespace(status_code=200, text='{}', json=lambda: live_models)
            res = cfg.action_test_ai_connection()

        self.assertEqual(res['params']['type'], 'success')
        self.assertIn('2 model(s)', res['params']['message'])
        self.assertTrue(cfg.pharma_ai_model_id)
        self.assertNotEqual(cfg.pharma_ai_model_id.id, old_snapshot.id)
        self.assertEqual(cfg.pharma_ai_model_id.provider, 'openai')
        self.assertEqual(
            set(self.env['pharma.ai.model'].search([('provider', '=', 'openai')]).mapped('model_code')),
            {'gpt-4o', 'gpt-4o-mini'},
        )

        # Gemini live probing filters out retired models (404 no longer available to new users)
        gem_cfg = Settings.create({
            'pharma_ai_verification_enabled': True,
            'pharma_ai_api_key': 'AQ.AbTestGeminiKey12345',
        })
        self.assertEqual(gem_cfg.pharma_ai_provider, 'gemini')
        gemini_catalog = {
            'models': [
                {'name': 'models/gemini-2.5-flash-lite', 'displayName': 'Gemini 2.5 Flash-Lite', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-2.5-flash-image', 'displayName': 'Nano Banana', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-3.5-transcribe', 'displayName': 'Gemini 3.5 Transcribe', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-3.5-flash', 'displayName': 'Gemini 3.5 Flash', 'supportedGenerationMethods': ['generateContent']},
                {'name': 'models/gemini-3.5-flash-lite', 'displayName': 'Gemini 3.5 Flash Lite', 'supportedGenerationMethods': ['generateContent']},
            ]
        }

        def _fake_gemini_probe(url, headers=None, json=None, timeout=6):
            if 'gemini-2.5-flash-lite' in url:
                return SimpleNamespace(status_code=404, text='no longer available to new users')
            return SimpleNamespace(status_code=200, text='{"ok": true}')

        with patch('odoo.addons.pharmaceutical_base.models.res_config_settings.requests.get') as mock_get, \
                patch('odoo.addons.pharmaceutical_base.models.pharma_ai_verification.requests.post', side_effect=_fake_gemini_probe) as mock_post:
            mock_get.return_value = SimpleNamespace(status_code=200, text='{}', json=lambda: gemini_catalog)
            gem_res = gem_cfg.action_test_ai_connection()

        self.assertEqual(gem_res['params']['type'], 'success')
        self.assertIn('2 model(s)', gem_res['params']['message'])
        self.assertEqual(
            set(self.env['pharma.ai.model'].search([('provider', '=', 'gemini')]).mapped('model_code')),
            {'gemini-3.5-flash', 'gemini-3.5-flash-lite'},
        )
        # Non-chat image/transcribe models were pre-filtered without wasting probe calls
        probed_urls = [c.args[0] for c in mock_post.call_args_list]
        self.assertFalse(any('image' in u or 'transcribe' in u for u in probed_urls))
        self.assertEqual(gem_cfg.pharma_ai_model_id.model_code, 'gemini-3.5-flash')

        gpt4o = self.env['pharma.ai.model'].search([('provider', '=', 'openai'), ('model_code', '=', 'gpt-4o')], limit=1)
        self.assertTrue(gpt4o)
        cfg.pharma_ai_model_id = gpt4o
        cfg.execute()
        self.assertEqual((icp.get_param('pharma_distribution.ai_model') or ""), 'gpt-4o')
        self.assertEqual(int(icp.get_param('pharma_distribution.ai_model_id') or 0), gpt4o.id)

