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
import logging

import requests
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class ResConfigSettings(models.TransientModel):
    """Configuration settings for the Pharmaceutical ERP module, allowing toggling of major features."""
    _inherit = 'res.config.settings'

    module_pharma_vendor_qualification = fields.Boolean(
        string='Enable Vendor Qualification',
        help='Manage Approved Vendor Lists (AVL), questionnaire portal, and PO enforcement.',
    )
    module_pharma_capa_deviation = fields.Boolean(
        string='Enable CAPA & Deviation Management',
        help='Manage CAPA and deviations linked with quality and manufacturing workflows.',
    )
    module_pharma_trend_monitoring = fields.Boolean(
        string='Enable Trend Monitoring (Out of Trend)',
        help='Flag results that pass their specification but fall outside the '
             'normal range QA approved for a watched parameter, with a trend chart.',
    )
    module_pharma_sop_training = fields.Boolean(
        string='Enable SOP & Training Management',
        help='Track SOP lifecycles, training records, and training-gated BMR step sign-offs.',
    )
    module_pharma_traceability_coa = fields.Boolean(
        string='Enable Traceability, CoA & Audit Trail',
        help='Enable Certificate of Analysis (CoA), batch genealogy, and audit trail.',
    )
    module_pharma_equipment_maintenance = fields.Boolean(
        string='Enable Equipment Qualification & Maintenance',
        help='GMP equipment register with qualification, calibration and '
             'cleaning, QA-verified maintenance, and equipment checks on '
             'manufacturing orders and QC results.',
    )
    module_pharma_retention_sample = fields.Boolean(
        string='Enable Retention Samples',
        help='Keep a reserve sample register for released batches: withdrawals, '
             'periodic examination and approved disposal.',
    )
    module_pharma_distribution = fields.Boolean(
        string='Enable Distribution',
        help='Customer registration and licenses, license checks on sale orders, '
             'storage classes, FEFO and expiry disposal, CoA on deliveries.',
    )
    module_pharma_cold_chain = fields.Boolean(
        string='Enable Cold Chain Management',
        help='Cold storage monitoring, logger uploads, temperature excursions and '
             'hold segregation.',
    )
    module_pharma_dispatch = fields.Boolean(
        string='Enable Dispatch & Shipments',
        help='Shipments per customer, qualified transporters and cold boxes, '
             'pre-loading checklist, transport documents and proof of delivery. '
             'Also enables Distribution.',
    )
    module_pharma_returns_recall = fields.Boolean(
        string='Enable Returns, Complaints & Recall',
        help='Delivery confirmation, returns into quarantine with QA decision and '
             'credit note, customer complaints and batch recalls.',
    )
    # GMP locations, stored per company on res.company.
    pharma_rejected_location_id = fields.Many2one(
        related='company_id.pharma_rejected_location_id',
        readonly=False,
        string='Rejected Location',
        help='Location where QC-rejected material is automatically moved.',
    )
    pharma_enforce_storage_class = fields.Boolean(
        related='company_id.pharma_enforce_storage_class',
        readonly=False,
        string='Enforce Storage Class',
        help='Restrict material transfers to locations matching their assigned Storage Class.',
    )
    # Qualification / passing scores, stored per company on res.company.
    pharma_vendor_approval_percentage = fields.Float(
        related='company_id.pharma_vendor_approval_percentage',
        readonly=False,
        string='Vendor Qualification Approval (%)',
        help='Minimum audit score (%) required for vendor approval.',
    )
    pharma_training_passing_score = fields.Float(
        related='company_id.pharma_training_passing_score',
        readonly=False,
        string='SOP Training Passing Percentage (%)',
        help='Minimum assessment score, as a percentage of the Total Score, required to pass SOP training.',
    )
    # Premium add-ons, always listed in Settings; the toggle installs them.
    module_pharma_device_capture = fields.Boolean(
        string='Device Capture',
        help='Installs the paid Device Capture add-on.',
    )
    pharma_device_capture_found = fields.Boolean(
        compute='_compute_pharma_premium_found',
        help='True when the Device Capture module is available on this server.',
    )
    # Vendor-neutral AI verification settings shared across customer and vendor workflows.
    pharma_ai_verification_enabled = fields.Boolean(
        string='Enable AI Customer & Vendor Verification',
        default=False,
        config_parameter='pharma_distribution.ai_verification_enabled',
        help='Use AI to check uploaded PDFs/images, expiry dates, and compliance answers for customer and vendor verifications.',
    )
    pharma_ai_api_key = fields.Char(
        string='AI API Key',
        config_parameter='pharma_distribution.ai_api_key',
        help='API key for your AI provider.',
    )
    pharma_ai_provider = fields.Char(
        string='Detected AI Provider',
        compute='_compute_pharma_ai_provider',
    )
    pharma_ai_model_id = fields.Many2one(
        comodel_name='pharma.ai.model',
        string='AI Model',
        config_parameter='pharma_distribution.ai_model_id',
        domain="[('provider', '=', pharma_ai_provider)]",
        help='Model fetched from your configured AI provider API key.',
    )
    pharma_ai_min_expiry_days = fields.Integer(
        string='Minimum Safe License Validity (Days)',
        default=30,
        config_parameter='pharma_distribution.ai_min_expiry_days',
        help='Optional expiry warning threshold (e.g. 30 days) for flagging licenses expiring soon during verification.',
    )

    def _compute_pharma_premium_found(self):
        """Offer a premium toggle only once its module is on the server."""
        Feature = self.env['pharma.premium.feature']
        for rec in self:
            rec.pharma_device_capture_found = Feature._pharma_feature_on_server('device_capture')

    def execute(self):
        """Install a premium add-on switched on here only when its module is
        in the addons path, listing it first if Update Apps List was not run."""
        if self.env.is_admin():
            features = self.env['pharma.premium.feature'].sudo().search([('module_name', '!=', False)])
            for feature in features:
                field_name = f'module_{feature.module_name}'
                if field_name not in self._fields or not self[field_name] or feature.is_installed:
                    continue
                if feature.module_state != 'available':
                    raise UserError(self.env._(
                        'The %(name)s module (%(module)s) is not on this server. '
                        'Purchase it on the Odoo Apps store and add it to the '
                        'addons path first.', name=feature.name, module=feature.module_name))
                feature._list_module()
        return super().execute()

    def set_values(self):
        """Block an out-of-range score or invalid AI configuration, then save."""
        if self.module_pharma_vendor_qualification and not 0 < self.pharma_vendor_approval_percentage <= 100:
            raise ValidationError(self.env._(
                'The Vendor Qualification Approval Percentage must be greater '
                'than zero and at most 100 when Vendor Qualification is enabled.'))
        if self.module_pharma_sop_training and not 0 < self.pharma_training_passing_score <= 100:
            raise ValidationError(self.env._(
                'The SOP Training Passing Percentage must be greater than zero '
                'and at most 100 when SOP & Training Management is enabled.'))
        for rec in self:
            if rec.pharma_ai_verification_enabled:
                api_key = (rec.pharma_ai_api_key or '').strip()
                if not api_key:
                    raise ValidationError(self.env._(
                        'Please enter an AI API Key when AI Customer & Vendor Verification is enabled.'
                    ))
                if rec.pharma_ai_min_expiry_days < 0:
                    raise ValidationError(self.env._(
                        'Minimum Safe License Validity (Days) cannot be negative.'
                    ))
        res = super().set_values()
        params = self.env['ir.config_parameter'].sudo()
        for rec in self:
            info = rec._detect_ai_provider(rec.pharma_ai_api_key)
            provider = info['provider'] if info else ''
            if rec.pharma_ai_model_id and (not provider or rec.pharma_ai_model_id.provider == provider):
                params.set_param('pharma_distribution.ai_model', rec.pharma_ai_model_id.model_code)
            else:
                params.set_param('pharma_distribution.ai_model', '')
        return res

    @api.depends('pharma_ai_api_key')
    def _compute_pharma_ai_provider(self):
        """Derive provider code from the configured API key prefix for dynamic model filtering."""
        for rec in self:
            info = self._detect_ai_provider(rec.pharma_ai_api_key)
            rec.pharma_ai_provider = info['provider'] if info else ''

    @api.onchange('pharma_ai_api_key')
    def _onchange_pharma_ai_api_key_fetch_models(self):
        """Fetch available live models dynamically when a valid API key is entered."""
        for rec in self:
            info = rec._detect_ai_provider(rec.pharma_ai_api_key)
            if not info:
                rec.pharma_ai_model_id = False
                continue
            if rec.pharma_ai_model_id and rec.pharma_ai_model_id.provider != info['provider']:
                rec.pharma_ai_model_id = False
            key = (rec.pharma_ai_api_key or '').strip()
            if len(key) < 12:
                continue
            try:
                response = requests.get(info['test_url'], headers=info['headers'], timeout=8)
                if response.status_code == 200:
                    data = response.json()
                    ai_models, default_rec = self.env['pharma.ai.verification.service'].sync_provider_models(
                        info['provider'], data, probe_api_key=key,
                    )
                    if ai_models and (not rec.pharma_ai_model_id or rec.pharma_ai_model_id not in ai_models):
                        rec.pharma_ai_model_id = default_rec
                    elif not ai_models:
                        rec.pharma_ai_model_id = False
            except Exception as exc:
                _logger.debug('AI models could not be loaded: %s', exc)

    def _detect_ai_provider(self, api_key):
        """Infer provider metadata and connection test request details from the API key prefix."""
        return self.env['pharma.ai.verification.service'].detect_provider(api_key)

    def action_test_ai_connection(self):
        """Auto-detect the AI provider from the entered API key and verify connectivity."""
        self.ensure_one()
        api_key = (self.pharma_ai_api_key or '').strip()
        if not api_key:
            raise UserError(self.env._('Please enter an AI API Key before testing the connection.'))

        provider_info = self._detect_ai_provider(api_key)
        if not provider_info:
            raise UserError(self.env._(
                'Could not auto-detect an AI provider from this key format. '
                'Supported auto-detected keys include OpenAI (sk-), Google Gemini (AIza / AQ.), '
                'Claude (sk-ant-), OpenRouter (sk-or-), Groq (gsk_), and xAI (xai-).'
            ))

        try:
            response = requests.get(
                provider_info['test_url'],
                headers=provider_info['headers'],
                timeout=10,
            )
        except requests.RequestException as exc:
            raise UserError(self.env._(
                'Could not reach %(provider)s API: %(error)s',
                provider=provider_info['label'],
                error=str(exc),
            )) from exc

        if response.status_code != 200:
            err_msg = response.text[:300]
            try:
                err_data = response.json()
                err_msg = (
                    (err_data.get('error') or {}).get('message')
                    if isinstance(err_data.get('error'), dict)
                    else err_data.get('message')
                ) or err_msg
            except ValueError:
                _logger.debug('The AI provider error response is not JSON.')
            raise UserError(self.env._(
                '%(provider)s connection failed (HTTP %(code)s): %(message)s',
                provider=provider_info['label'],
                code=response.status_code,
                message=err_msg,
            ))

        loaded_count = 0
        had_candidates = False
        try:
            resp_json = response.json()
            service = self.env['pharma.ai.verification.service']
            had_candidates = bool(service._parse_models_payload(provider_info['provider'], resp_json))
            ai_models, default_rec = service.sync_provider_models(
                provider_info['provider'], resp_json, probe_api_key=api_key,
            )
            loaded_count = len(ai_models)
            if ai_models and (not self.pharma_ai_model_id or self.pharma_ai_model_id not in ai_models):
                self.pharma_ai_model_id = default_rec
            elif not ai_models:
                self.pharma_ai_model_id = False
        except ValueError:
            _logger.debug('The AI provider model list is not JSON.')

        if had_candidates and not loaded_count:
            raise UserError(self.env._(
                'Connected to %(provider)s, but none of its listed models are currently supported or enabled '
                'for your API key/billing tier.',
                provider=provider_info['label'],
            ))

        msg = (
            self.env._(
                'Verified %(provider)s API credentials and loaded %(count)s model(s).',
                provider=provider_info['label'],
                count=loaded_count,
            )
            if loaded_count
            else self.env._('Verified %(provider)s API credentials successfully.', provider=provider_info['label'])
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('AI Connection Successful'),
                'message': msg,
                'type': 'success',
                'sticky': False,
            },
        }
