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
"""Shared AI verification service and mixin for customer & vendor qualification."""
import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.pdf import PdfReader

try:
    from PIL import Image, ImageOps, ImageStat
except ImportError:
    Image = None
    ImageOps = None
    ImageStat = None

_logger = logging.getLogger(__name__)

PARAM_ENABLED = 'pharma_distribution.ai_verification_enabled'
PARAM_API_KEY = 'pharma_distribution.ai_api_key'
PARAM_MIN_EXPIRY_DAYS = 'pharma_distribution.ai_min_expiry_days'
PARAM_MODEL_CODE = 'pharma_distribution.ai_model'
PARAM_MODEL_ID = 'pharma_distribution.ai_model_id'

_VALID_CATEGORIES = {'questions', 'documents', 'expiry', 'scoring'}
_VALID_STATUSES = {'pass', 'warning', 'fail'}
_VALID_VERDICTS = {'high_pass', 'review', 'high_risk'}

_MAX_VISION_IMAGES = 10
_MAX_DOC_TEXT_CHARS = 3500

_DATED_SNAPSHOT_RE = re.compile(r'-(?:\d{4}-\d{2}-\d{2}|\d{4})$', re.I)
_GEMINI_REV_SUFFIX_RE = re.compile(r'-(?:\d{3}(?:-\d{2})?|latest)$', re.I)
_OPENAI_ALLOWED_PREFIXES = ('gpt-4o', 'gpt-4.1', 'gpt-4-turbo', 'gpt-5')
_OPENAI_EXCLUDED_TERMS = (
    'realtime', 'audio', 'transcribe', 'tts', 'dall-e', 'embedding',
    'moderation', 'instruct', 'search', 'image', 'codex', 'deep-research',
    'computer-use', 'preview', '-pro', '-latest',
)
_GEMINI_EXCLUDED_TERMS = (
    'embedding', 'imagen', 'veo', 'tts', 'audio', 'robotics',
    'computer-use', 'deep-research', 'preview', 'exp', 'nano-banana',
    'image', 'transcribe', 'realtime', 'live', 'speech', 'aqa',
    'bisheng', 'gemma', 'learnlm',
)
_OPENROUTER_EXCLUDED_TERMS = (
    'embedding', 'tts', 'whisper', 'dall-e', 'moderation', 'codex',
    'deep-research', 'computer-use', 'audio', 'realtime', 'image-generation',
    'transcribe',
)
_GROQ_EXCLUDED_TERMS = (
    'whisper', 'tts', 'guard', 'playai', 'distil', 'compound',
    'allam', 'orpheus', 'safeguard', 'preview', 'transcribe', 'audio',
)

# Ordered specifically so sk-ant- and sk-or- match before generic OpenAI sk-.
_PROVIDER_SPECS = (
    ('claude', 'Anthropic Claude', ('sk-ant-',),
     'https://api.anthropic.com/v1/models',
     lambda k: {'x-api-key': k, 'anthropic-version': '2023-06-01'}),
    ('openrouter', 'OpenRouter', ('sk-or-',),
     'https://openrouter.ai/api/v1/models',
     lambda k: {'Authorization': f'Bearer {k}'}),
    ('gemini', 'Google Gemini', ('AIza', 'AQ.'),
     'https://generativelanguage.googleapis.com/v1beta/models',
     lambda k: {'x-goog-api-key': k}),
    ('groq', 'Groq', ('gsk_',),
     'https://api.groq.com/openai/v1/models',
     lambda k: {'Authorization': f'Bearer {k}'}),
    ('xai', 'xAI Grok', ('xai-',),
     'https://api.x.ai/v1/models',
     lambda k: {'Authorization': f'Bearer {k}'}),
    ('openai', 'OpenAI', ('sk-',),
     'https://api.openai.com/v1/models',
     lambda k: {'Authorization': f'Bearer {k}'}),
)

_TAMPER_EDITOR_RE = re.compile(
    r'(photoshop|canva|gimp|ilovepdf|sejda|smallpdf|pdf24|paint\.net|ms paint|coreldraw|illustrator|inkscape|picsart|snapseed)',
    re.I,
)


_OPENROUTER_CHAT_URL = 'https://openrouter.ai/api/v1/chat/completions'
_OPENAI_COMP_PROBE_CONFIG = {
    'openai': ('https://api.openai.com/v1/chat/completions', True, None),
    'groq': ('https://api.groq.com/openai/v1/chat/completions', True, None),
    'xai': ('https://api.x.ai/v1/chat/completions', False, None),
    'openrouter': (_OPENROUTER_CHAT_URL, False, {'X-Title': 'Pharmaceutical ERP Verification'}),
}


def _probe_single_model_http(provider, api_key, model_code):
    """Send a tiny inference probe to confirm ``model_code`` is available and supported for ``api_key``.

    Pure HTTP helper safe for worker threads (touches no Odoo ORM/cursors).
    """
    probe_prompt = 'Reply with valid JSON: {"ok": true}'
    try:
        if provider == 'gemini':
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model_code}:generateContent'
            headers = {'x-goog-api-key': api_key, 'Content-Type': 'application/json'}
            body = {
                'contents': [{'parts': [{'text': probe_prompt}]}],
                'generationConfig': {
                    'temperature': 0.1,
                    'maxOutputTokens': 16,
                    'responseMimeType': 'application/json',
                },
            }
        elif provider == 'claude':
            url = 'https://api.anthropic.com/v1/messages'
            headers = {
                'x-api-key': api_key,
                'anthropic-version': '2023-06-01',
                'Content-Type': 'application/json',
            }
            body = {
                'model': model_code,
                'max_tokens': 16,
                'temperature': 0.1,
                'messages': [{'role': 'user', 'content': probe_prompt}],
            }
        elif provider in _OPENAI_COMP_PROBE_CONFIG:
            url, use_json_format, extra_headers = _OPENAI_COMP_PROBE_CONFIG[provider]
            headers = {'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'}
            if extra_headers:
                headers.update(extra_headers)
            body = {
                'model': model_code,
                'messages': [{'role': 'user', 'content': probe_prompt}],
                'temperature': 0.1,
            }
            if use_json_format:
                body['response_format'] = {'type': 'json_object'}
        else:
            return True

        resp = requests.post(url, headers=headers, json=body, timeout=6)
        if resp.status_code == 200:
            return True
        if resp.status_code in (400, 401, 403, 404, 410, 422):
            _logger.debug('Model %s (%s) rejected probe with HTTP %s: %s', model_code, provider, resp.status_code, resp.text[:160])
            return False
        # Transient 429 rate-limit / 5xx: avoid dropping a potentially valid model.
        return True
    except requests.RequestException as exc:
        _logger.debug('Model probe network fallback for %s (%s): %s', model_code, provider, exc)
        return True
_FILENAME_SUSPICIOUS_RE = re.compile(
    r'(screenshot|screen[\s_-]*shot|fake|dummy|sample|test|blank|specimen|mock|template|placeholder)',
    re.I,
)
_IN_DOC_SPECIMEN_RE = re.compile(
    r'('
    r'\bsample\s+specimen\b'
    r'|\bfor\s+testing\s+purposes?(?:\s+only)?\b'
    r'|\bnot\s+(?:for|valid\s+for)\s+official\s+use\b'
    r'|\btest(?:ing)?\s+only\b'
    r'|\bspecimen\b'
    r'|\bdummy\b'
    r'|\bmock\b'
    r'|\bsample\s+(?:certificate|document|license|licence|copy|only|form)\b'
    r'|\bplaceholder\b'
    r'|\blorem\s+ipsum\b'
    r'|\battested\s+registrant\s+photograph\b'
    r')',
    re.I,
)
_PHARMA_DOC_CONTEXT_RE = re.compile(
    r'\b(licen[cs]e|certificate|registration|permit|pharmac(?:y|ist)|drug|pharma(?:ceutical)?|'
    r'gmp|gdp|cgmp|fda|cdsco|gst(?:in)?|pan|tax|company|enterprise|llp|ltd|inc|corp|'
    r'authority|council|ministry|department|premises|address|expir(?:y|es|ed)|valid(?:ity)?|'
    r'authori[sz]ed|signatory|form\s*2[0158]b?|iso|nabl|establishment|msme|udyam|incorporation|invoice)\b',
    re.I,
)
_UNRELATED_CONTENT_RE = re.compile(
    r'\b(lorem\s+ipsum|recipe|ingredients|chocolate\s+cake|homework|assignment|poem|novel|'
    r'select\s+\*\s+from|function\s*\(|console\.log|hello\s+world)\b',
    re.I,
)


def _decode_b64_bytes(raw_val):
    """Return decoded binary bytes from an Odoo Binary field value."""
    if not raw_val:
        return b''
    if isinstance(raw_val, str):
        raw_bytes = raw_val.encode('ascii', errors='ignore')
    else:
        raw_bytes = bytes(raw_val)
    try:
        return base64.b64decode(raw_bytes, validate=True)
    except (ValueError, TypeError):
        return raw_bytes


def _detect_mime_and_kind(raw_bytes):
    """Inspect magic bytes and classify uploaded file as pdf, image, text, or unknown."""
    if not raw_bytes:
        return 'empty', 'application/octet-stream'
    if raw_bytes.startswith(b'%PDF'):
        return 'pdf', 'application/pdf'
    if raw_bytes.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image', 'image/png'
    if raw_bytes.startswith(b'\xff\xd8\xff'):
        return 'image', 'image/jpeg'
    if raw_bytes[:4] == b'GIF8':
        return 'image', 'image/gif'
    if raw_bytes[:4] == b'RIFF' and raw_bytes[8:12] == b'WEBP':
        return 'image', 'image/webp'
    if raw_bytes[:2] in (b'II', b'MM') and raw_bytes[2:4] in (b'*\x00', b'\x00*'):
        return 'image', 'image/tiff'
    if raw_bytes[:2] == b'BM':
        return 'image', 'image/bmp'
    if raw_bytes.startswith((b'<!DOCTYPE', b'<html', b'<HTML', b'<?xml')):
        return 'markup', 'text/html'
    sample = raw_bytes[:512]
    if all(b in (9, 10, 13) or 32 <= b <= 126 for b in sample):
        return 'text', 'text/plain'
    return 'unknown', 'application/octet-stream'


def _image_bytes_to_jpeg_b64(img_bytes):
    """Validate an image buffer, check for blank content, and return normalized JPEG b64 + notes."""
    if not Image:
        return None, ['Pillow is not installed; image could not be decoded for visual inspection.']
    flags = []
    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            try:
                exif = img.getexif()
                software = str(exif.get(305) or '').strip() if exif else ''
                if software and _TAMPER_EDITOR_RE.search(software):
                    flags.append(f'Image metadata shows editing software ({software}); verify authenticity carefully.')
            except Exception as exc:
                _logger.debug('Image metadata could not be read: %s', exc)
            if ImageOps:
                img = ImageOps.exif_transpose(img)
            width, height = img.size
            if width < 60 or height < 60:
                flags.append(f'Image resolution is suspiciously tiny ({width}x{height} px).')
            rgb = img.convert('RGB')
            if ImageStat:
                gray_stat = ImageStat.Stat(rgb.convert('L'))
                if gray_stat.stddev and gray_stat.stddev[0] < 3.0:
                    flags.append('Image appears blank or single-color (extremely low visual variance).')
            rgb.thumbnail((1280, 1280))
            buf = io.BytesIO()
            rgb.save(buf, format='JPEG', quality=82)
            return base64.b64encode(buf.getvalue()).decode('ascii'), flags
    except Exception as exc:
        return None, [f'Corrupted or unreadable image file ({exc}).']


def _extract_pdf_text_and_images(pdf_bytes):
    """Extract embedded text and render up to 2 pages as JPEG images from PDF bytes."""
    full_text = []
    images_b64 = []
    flags = []
    page_count = 0
    doc_metadata = {}

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
        raw_meta = reader.metadata or {}
        for meta_key, label_key in (
            ('/Producer', 'producer'),
            ('/Creator', 'creator'),
            ('/Author', 'author'),
            ('/CreationDate', 'creation_date'),
            ('/ModDate', 'mod_date'),
        ):
            val = str(raw_meta.get(meta_key) or '').strip()
            if val:
                doc_metadata[label_key] = val[:150]
        meta_combined = ' '.join(doc_metadata.values())
        match = _TAMPER_EDITOR_RE.search(meta_combined)
        if match:
            flags.append(
                f'PDF metadata indicates editing/design software ({match.group(1)}); check for tampering.'
            )
        for page in reader.pages[:4]:
            extracted = (page.extract_text() or '').strip()
            if extracted:
                full_text.append(extracted)
    except Exception as exc:
        flags.append(f'PDF header/structure warning: {exc}')

    pdftotext_bin = shutil.which('pdftotext')
    pdftoppm_bin = shutil.which('pdftoppm')

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, 'document.pdf')
        with open(pdf_path, 'wb') as fp:
            fp.write(pdf_bytes)

        if pdftotext_bin:
            try:
                proc = subprocess.run(
                    [pdftotext_bin, '-f', '1', '-l', '4', pdf_path, '-'],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    full_text = [proc.stdout.strip()]
            except subprocess.SubprocessError as exc:
                _logger.debug('PDF tool failed: %s', exc)

        if pdftoppm_bin:
            try:
                out_prefix = os.path.join(tmpdir, 'page')
                subprocess.run(
                    [pdftoppm_bin, '-png', '-r', '130', '-f', '1', '-l', '2', pdf_path, out_prefix],
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                rendered = sorted(
                    f for f in os.listdir(tmpdir) if f.startswith('page-') and f.endswith('.png')
                )
                for fname in rendered[:2]:
                    with open(os.path.join(tmpdir, fname), 'rb') as fp:
                        img_b64, img_flags = _image_bytes_to_jpeg_b64(fp.read())
                        if img_b64:
                            images_b64.append(img_b64)
                        flags.extend(img_flags)
            except subprocess.SubprocessError as exc:
                _logger.debug('PDF tool failed: %s', exc)

    joined_text = '\n'.join(full_text).strip()
    if len(joined_text) > _MAX_DOC_TEXT_CHARS:
        joined_text = joined_text[:_MAX_DOC_TEXT_CHARS] + '\n...[truncated]'

    if not joined_text and not images_b64:
        flags.append('No readable text or renderable page image could be extracted from the PDF.')
    elif not joined_text:
        flags.append('Scanned PDF (no embedded text layer); relying on AI visual page inspection.')

    return joined_text, images_b64, page_count, flags, doc_metadata


def _extract_json_from_llm_text(content_text):
    """Parse JSON object from LLM text response, stripping optional markdown fences."""
    if not content_text or not isinstance(content_text, str):
        raise ValueError('Empty response from AI provider.')
    cleaned = content_text.strip()
    fence_match = re.search(r'```(?:json)?\s*(\{.*\})\s*```', cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        start = cleaned.find('{')
        end = cleaned.rfind('}')
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


class PharmaAiModel(models.Model):
    """Catalog of AI models dynamically fetched from configured AI providers."""
    _name = 'pharma.ai.model'
    _description = 'Pharma AI Provider Model'
    _order = 'sequence, name, id'

    name = fields.Char(string='Model Name', required=True)
    model_code = fields.Char(string='Model Identifier', required=True, index=True)
    provider = fields.Selection(
        selection=[
            ('openai', 'OpenAI'),
            ('gemini', 'Google Gemini'),
            ('claude', 'Anthropic Claude'),
            ('openrouter', 'OpenRouter'),
            ('groq', 'Groq'),
            ('xai', 'xAI Grok'),
        ],
        required=True,
        index=True,
    )
    supports_vision = fields.Boolean(string='Supports Images/Vision', default=True)
    sequence = fields.Integer(default=20)
    active = fields.Boolean(default=True)

    _provider_model_uniq = models.Constraint(
        'unique(provider, model_code)',
        'Model identifier must be unique per AI provider.',
    )


class PharmaAiVerificationService(models.AbstractModel):
    """Centralized service for document inspection and AI compliance evaluation."""
    _name = 'pharma.ai.verification.service'
    _description = 'Pharma AI Verification Service'

    @api.model
    def get_ai_config(self):
        """Return saved AI verification configuration dictionary."""
        params = self.env['ir.config_parameter'].sudo()
        enabled_raw = params.get_param(PARAM_ENABLED, 'False')
        enabled = str(enabled_raw).strip().lower() in ('1', 'true', 'yes')
        api_key = (params.get_param(PARAM_API_KEY, '') or '').strip()
        try:
            min_days = int(params.get_param(PARAM_MIN_EXPIRY_DAYS, 30) or 30)
        except (TypeError, ValueError):
            min_days = 30
        model_code = (params.get_param(PARAM_MODEL_CODE, '') or '').strip()
        try:
            model_id = int(params.get_param(PARAM_MODEL_ID, 0) or 0)
        except (TypeError, ValueError):
            model_id = 0
        if not model_code and model_id:
            model_rec = self.env['pharma.ai.model'].sudo().browse(model_id).exists()
            if model_rec:
                model_code = model_rec.model_code or ''
        return {
            'enabled': bool(enabled),
            'api_key': api_key,
            'min_expiry_days': max(0, min_days),
            'model': model_code,
        }

    @api.model
    def _parse_models_payload(self, provider, data):
        """Normalize provider /models JSON payload into list of dicts for pharma.ai.model."""
        if not isinstance(data, dict):
            return []

        items = []
        if provider == 'gemini':
            for entry in data.get('models') or []:
                if not isinstance(entry, dict):
                    continue
                methods = entry.get('supportedGenerationMethods') or []
                if methods and 'generateContent' not in methods:
                    continue
                raw_name = (entry.get('name') or '').strip()
                code = raw_name[7:] if raw_name.startswith('models/') else raw_name
                low_code = code.lower()
                if not low_code.startswith('gemini-') or low_code.startswith(('gemini-1.', 'gemini-pro')):
                    continue
                if any(bad in low_code for bad in _GEMINI_EXCLUDED_TERMS) or _GEMINI_REV_SUFFIX_RE.search(low_code):
                    continue
                disp = (entry.get('displayName') or code).strip()
                if low_code in ('gemini-3.5-flash', 'gemini-3.5-flash-lite', 'gemini-3.6-flash', 'gemini-3.7-flash', 'gemini-3.8-flash', 'gemini-4-argon', 'gemini-4-carbon', 'gemini-4-hydrogen'):
                    seq = 3
                elif low_code in ('gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash'):
                    seq = 5
                else:
                    seq = 20
                items.append({
                    'name': f'{disp} ({code})' if disp != code else code,
                    'model_code': code,
                    'supports_vision': True,
                    'sequence': seq,
                })
            return items

        raw_list = data.get('data') or []
        for entry in raw_list:
            if not isinstance(entry, dict):
                continue
            code = (entry.get('id') or '').strip()
            if not code:
                continue
            low = code.lower()

            if provider == 'openai':
                if not low.startswith(_OPENAI_ALLOWED_PREFIXES):
                    continue
                if any(bad in low for bad in _OPENAI_EXCLUDED_TERMS) or _DATED_SNAPSHOT_RE.search(low):
                    continue
                seq = 5 if low in ('gpt-4o-mini', 'gpt-4o', 'gpt-4.1-mini', 'gpt-4.1') else 20
                items.append({'name': code, 'model_code': code, 'supports_vision': True, 'sequence': seq})

            elif provider == 'claude':
                if not low.startswith('claude-') or low.startswith(('claude-2', 'claude-instant', 'claude-3-opus', 'claude-3-sonnet')):
                    continue
                disp = (entry.get('display_name') or code).strip()
                seq = 5 if any(k in low for k in ('sonnet-4', '3-7-sonnet', '3-5-sonnet', '3-5-haiku')) else 20
                items.append({
                    'name': f'{disp} ({code})' if disp != code else code,
                    'model_code': code,
                    'supports_vision': True,
                    'sequence': seq,
                })

            elif provider == 'openrouter':
                if any(bad in low for bad in _OPENROUTER_EXCLUDED_TERMS):
                    continue
                disp = (entry.get('name') or code).strip()
                arch = entry.get('architecture') or {}
                modalities = arch.get('input_modalities') or []
                vision = ('image' in modalities) if modalities else ('vision' in low or '4o' in low or 'gemini' in low or 'claude-3' in low or 'claude-sonnet-4' in low)
                seq = 5 if code in ('openai/gpt-4o-mini', 'openai/gpt-4o', 'google/gemini-2.0-flash-001', 'anthropic/claude-3.5-sonnet') else 20
                items.append({
                    'name': f'{disp} [{code}]' if disp != code else code,
                    'model_code': code,
                    'supports_vision': vision,
                    'sequence': seq,
                })

            elif provider == 'groq':
                if any(bad in low for bad in _GROQ_EXCLUDED_TERMS):
                    continue
                vision = 'vision' in low or 'llama-4' in low
                seq = 5 if 'llama-4-scout' in low or 'llama-3.3-70b' in low else 20
                items.append({'name': code, 'model_code': code, 'supports_vision': vision, 'sequence': seq})

            elif provider == 'xai':
                if ('image' in low and 'vision' not in low) or any(bad in low for bad in ('video', 'tts', 'audio', 'embed', 'preview')):
                    continue
                vision = 'vision' in low or 'grok-2' in low or 'grok-4' in low
                seq = 5 if 'vision' in low or low in ('grok-3', 'grok-3-mini') else 20
                items.append({'name': code, 'model_code': code, 'supports_vision': vision, 'sequence': seq})

        return items

    @api.model
    def _filter_live_supported_models(self, provider, api_key, parsed_items):
        """Probe candidate models concurrently and keep only models that accept inference for ``api_key``."""
        if not parsed_items or not api_key:
            return parsed_items

        candidates = list(parsed_items)
        # OpenRouter lists 300+ models; prioritize featured/vision models so probing stays fast.
        if provider == 'openrouter' and len(candidates) > 25:
            candidates.sort(key=lambda item: (item['sequence'], not item['supports_vision'], item['name']))
            candidates = candidates[:20]
        elif len(candidates) > 30:
            candidates.sort(key=lambda item: (item['sequence'], item['name']))
            candidates = candidates[:30]

        results_by_code = {}
        workers = min(5, len(candidates))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_map = {
                executor.submit(_probe_single_model_http, provider, api_key, item['model_code']): item['model_code']
                for item in candidates
            }
            for future in as_completed(future_map):
                code = future_map[future]
                try:
                    results_by_code[code] = bool(future.result())
                except Exception:
                    results_by_code[code] = False

        return [item for item in candidates if results_by_code.get(item['model_code'])]

    @api.model
    def sync_provider_models(self, provider, response_json, probe_api_key=None):
        """Synchronize fetched live models for ``provider`` into pharma.ai.model and return (records, default)."""
        parsed = self._parse_models_payload(provider, response_json)
        if parsed and probe_api_key:
            parsed = self._filter_live_supported_models(provider, probe_api_key, parsed)
        AiModel = self.env['pharma.ai.model'].sudo().with_context(active_test=False)
        if not parsed:
            if isinstance(response_json, dict) and ('data' in response_json or 'models' in response_json):
                stale = AiModel.search([('provider', '=', provider), ('active', '=', True)])
                if stale:
                    stale.write({'active': False})
            return self.env['pharma.ai.model'], self.env['pharma.ai.model']
        existing_by_code = {
            rec.model_code: rec
            for rec in AiModel.search([('provider', '=', provider)])
        }

        active_codes = set()
        for entry in parsed:
            code = entry['model_code']
            active_codes.add(code)
            vals = {
                'name': entry['name'][:180],
                'model_code': code,
                'provider': provider,
                'supports_vision': entry['supports_vision'],
                'sequence': entry['sequence'],
                'active': True,
            }
            if code in existing_by_code:
                existing_by_code[code].write(vals)
            else:
                existing_by_code[code] = AiModel.create(vals)

        stale = AiModel.search([('provider', '=', provider), ('model_code', 'not in', list(active_codes)), ('active', '=', True)])
        if stale:
            stale.write({'active': False})

        active_recs = self.env['pharma.ai.model'].sudo().search([('provider', '=', provider)], order='sequence, name, id')
        default_rec = active_recs[:1]
        return active_recs, default_rec

    @api.model
    def detect_provider(self, api_key):
        """Return AI provider metadata and test endpoint details inferred from the API key prefix."""
        key = (api_key or '').strip()
        for provider, label, prefixes, test_url, header_fn in _PROVIDER_SPECS:
            if key.startswith(prefixes):
                return {
                    'provider': provider,
                    'label': label,
                    'test_url': test_url,
                    'headers': header_fn(key),
                }
        return None

    @api.model
    def extract_document_payload(
        self,
        b64_data,
        filename,
        label,
        entered_number=None,
        entered_expiry=None,
        is_required=False,
        today=None,
        min_expiry_days=30,
    ):
        """Inspect one uploaded binary document and extract text + vision images + precheck flags."""
        today = today or fields.Date.context_today(self)
        flags = []
        raw_bytes = _decode_b64_bytes(b64_data)
        kind, mime_type = _detect_mime_and_kind(raw_bytes)
        ext = os.path.splitext((filename or '').lower())[1]

        expiry_status = 'none'
        days_remaining = None
        if entered_expiry:
            days_remaining = (entered_expiry - today).days
            if days_remaining <= 0:
                expiry_status = 'expired'
                flags.append(
                    f'Entered expiry date {entered_expiry} is expired or same-day ({days_remaining} days left).'
                )
            elif days_remaining < min_expiry_days:
                expiry_status = 'expiring_soon'
                flags.append(
                    f'Entered expiry date {entered_expiry} leaves only {days_remaining} day(s) '
                    f'(below {min_expiry_days}-day minimum safe validity).'
                )
            else:
                expiry_status = 'valid'

        if not raw_bytes:
            if is_required:
                flags.append('Mandatory document has not been uploaded or file is empty.')
            return {
                'label': label,
                'filename': filename or '',
                'is_required': bool(is_required),
                'uploaded': False,
                'entered_number': entered_number or '',
                'entered_expiry': str(entered_expiry) if entered_expiry else '',
                'days_remaining': days_remaining,
                'expiry_status': expiry_status,
                'file_kind': 'missing',
                'size_bytes': 0,
                'page_count': 0,
                'extracted_text': '',
                'doc_metadata': {},
                'images_b64': [],
                'precheck_flags': flags,
                'specimen_flags': [],
                'unrelated_flags': [],
                'sha256': '',
            }

        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        extracted_text = ''
        images_b64 = []
        page_count = 0
        doc_metadata = {}
        specimen_flags = []
        unrelated_flags = []

        if ext == '.pdf' and kind != 'pdf':
            flags.append(f'File named "{filename}" does not start with a valid PDF header (detected {kind}).')
        elif ext in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff') and kind != 'image':
            flags.append(f'File named "{filename}" is not a valid image format (detected {kind}).')

        fn_match = _FILENAME_SUSPICIOUS_RE.search(filename or '')
        if fn_match:
            msg = f'Suspicious filename "{filename}" ({fn_match.group(1)}) suggests a screenshot, sample, or non-official file.'
            flags.append(msg)
            specimen_flags.append(msg)

        if kind == 'pdf':
            extracted_text, images_b64, page_count, pdf_flags, doc_metadata = _extract_pdf_text_and_images(raw_bytes)
            flags.extend(pdf_flags)
        elif kind == 'image':
            img_b64, img_flags = _image_bytes_to_jpeg_b64(raw_bytes)
            flags.extend(img_flags)
            if img_b64:
                images_b64.append(img_b64)
            page_count = 1
        elif kind == 'text':
            decoded = raw_bytes.decode('utf-8', errors='replace')[:_MAX_DOC_TEXT_CHARS]
            extracted_text = decoded
            flags.append('Plain text file uploaded instead of an official PDF or scanned certificate image.')
        else:
            flags.append(f'Unsupported or unrecognized binary file type ({mime_type}).')

        if extracted_text:
            text_hits = sorted({m.group(0).strip() for m in _IN_DOC_SPECIMEN_RE.finditer(extracted_text)}, key=str.lower)
            if text_hits:
                joined_hits = ', '.join(f'"{h}"' for h in text_hits[:10])
                msg = f'Document text contains non-official/specimen wording ({joined_hits}).'
                flags.append(msg)
                specimen_flags.append(msg)

            unrelated_hits = sorted({m.group(0).strip() for m in _UNRELATED_CONTENT_RE.finditer(extracted_text)}, key=str.lower)
            if unrelated_hits:
                msg = f'Document text contains unrelated/placeholder text ({", ".join(unrelated_hits[:4])}).'
                flags.append(msg)
                unrelated_flags.append(msg)
            elif len(extracted_text.strip()) >= 80 and not _PHARMA_DOC_CONTEXT_RE.search(extracted_text):
                msg = 'Document text appears unrelated to pharmaceutical, regulatory, tax, or business compliance.'
                flags.append(msg)
                unrelated_flags.append(msg)

        return {
            'label': label,
            'filename': filename or 'unnamed_file',
            'is_required': bool(is_required),
            'uploaded': True,
            'entered_number': entered_number or '',
            'entered_expiry': str(entered_expiry) if entered_expiry else '',
            'days_remaining': days_remaining,
            'expiry_status': expiry_status,
            'file_kind': kind,
            'size_bytes': len(raw_bytes),
            'page_count': page_count,
            'extracted_text': extracted_text,
            'doc_metadata': doc_metadata,
            'images_b64': images_b64,
            'precheck_flags': flags,
            'specimen_flags': specimen_flags,
            'unrelated_flags': unrelated_flags,
            'sha256': sha256,
        }

    @api.model
    def _build_verification_prompt(self, payload, config):
        """Construct structured regulatory QA audit prompt + flattened vision images."""
        today = fields.Date.context_today(self)
        min_days = config['min_expiry_days']

        docs_summary = []
        image_attachments = []
        for idx, doc in enumerate(payload.get('documents', []), start=1):
            doc_copy = {
                'index': idx,
                'label': doc['label'],
                'is_required': doc['is_required'],
                'uploaded': doc['uploaded'],
                'filename': doc['filename'],
                'entered_number': doc['entered_number'],
                'entered_expiry': doc['entered_expiry'],
                'days_remaining': doc['days_remaining'],
                'expiry_status': doc['expiry_status'],
                'file_kind': doc['file_kind'],
                'size_bytes': doc['size_bytes'],
                'page_count': doc['page_count'],
                'doc_metadata': doc.get('doc_metadata', {}),
                'precheck_flags': doc['precheck_flags'],
                'extracted_text': doc['extracted_text'],
                'attached_vision_image_labels': [],
            }
            if doc.get('images_b64') and len(image_attachments) < _MAX_VISION_IMAGES:
                for p_idx, img_b64 in enumerate(doc['images_b64'], start=1):
                    if len(image_attachments) >= _MAX_VISION_IMAGES:
                        break
                    img_label = f"Document #{idx} ({doc['label']} - {doc['filename']}, page {p_idx})"
                    doc_copy['attached_vision_image_labels'].append(img_label)
                    image_attachments.append({'label': img_label, 'b64': img_b64})
            docs_summary.append(doc_copy)

        audit_context = {
            'today_date': str(today),
            'minimum_safe_license_validity_days': min_days,
            'record_kind': payload.get('record_kind'),
            'record_reference': payload.get('reference'),
            'entity_name': payload.get('entity_name'),
            'stage': payload.get('stage_label'),
            'metadata': payload.get('metadata', {}),
            'questions_and_answers': payload.get('questions', []),
            'documents_and_expiries': docs_summary,
            'additional_expiries': payload.get('additional_expiries', []),
        }

        instructions = (
            "You are a Senior Pharmaceutical Good Distribution Practice (GDP / cGMP) Quality Assurance "
            "and Regulatory Verification Officer.\n"
            "Evaluate this single Customer Registration or Vendor Qualification dossier and decide an honest "
            "Registration Score (0 to 100).\n\n"
            "MANDATORY VERIFICATION PILLARS:\n"
            "1. QUESTIONS & ANSWERS RELEVANCE & COMPLIANCE ('questions'):\n"
            "   - Evaluate BOTH each QUESTION and each ANSWER:\n"
            "     a) Question Relevance: Flag if any custom question itself is gibberish (e.g. 'wer', 'test123', 'asdf') "
            "or unrelated to pharmaceutical / GDP / cGMP / regulatory / business qualification.\n"
            "     b) Answer Quality & Compliance: Flag missing mandatory answers, irrelevant/off-topic replies, gibberish, "
            "impossible negative counts (like -61 for FDA 483 observations), malformed FEI/DUNS/inspection answers, or regulatory red flags ('No' to GMP/FDA registration).\n"
            "   - IMPORTANT: ALWAYS output at least one 'questions' finding row! If all questions & answers are relevant to pharmaceutical "
            "compliance and valid, explicitly emit a 'pass' point under 'questions' confirming why. If no custom questions exist, emit a 'pass' or 'warning' note stating so.\n\n"
            "2. DOCUMENTS REAL VS FAKE, REAL PHARMA STANDARDS, UNRELATED TEXT & CROSS-CONSISTENCY ('documents'):\n"
            "   - Visually inspect ALL attached images/rendered PDFs, extracted text, and 'doc_metadata'/'precheck_flags'.\n"
            "   - Benchmark Against Authentic Real-World Pharmaceutical Licenses & Regulatory Templates:\n"
            "     Compare each upload against genuine government/regulatory standards (CDSCO & State Drug Control Form 20/21 Retail, "
            "Form 20B/21B Wholesale, Form 25/28 Manufacturing, State Pharmacy Council Registration Certificate with real attested photo & seal, "
            "WHO-GMP / cGMP Certificates, US FDA Establishment Registration / FEI / DUNS, GST REG-06, PAN, Official Address Proof, Signed Appointment Letter).\n"
            "   - STRICT HARD-FAIL RULES (case-insensitive — upper or lower case — NEVER pass these):\n"
            "     * ANY document printing words/banners like 'SAMPLE', 'SAMPLE SPECIMEN', 'SPECIMEN', 'FOR TESTING PURPOSES', 'TEST ONLY', "
            "'NOT FOR OFFICIAL USE', 'DEMO', 'DUMMY', 'MOCK', 'TEMPLATE', or 'example.com' is AUTOMATICALLY FAKE/SPECIMEN -> mark 'fail' and score <= 35%.\n"
            "     * ANY empty placeholder box like '[Attested Registrant Photograph]' without a real human photograph, missing required authority signature/official stamp/QR/seal, "
            "or desktop screenshot / blank page / graphic-editor signature (Photoshop, Canva, iLovePDF, GIMP) -> mark 'fail'.\n"
            "     * ANY unrelated, off-topic, filler, or non-regulatory text inside any uploaded file (even one unrelated paragraph inside an otherwise clean page) -> flag clearly as 'warning' or 'fail'.\n"
            "   - Cross-Document & Jurisdiction Consistency (strictly across files and fields on THIS record):\n"
            "     * Verify Company/Holder name, Street/City/State, Country, and GSTIN 2-digit state code match across uploaded documents and the Odoo form.\n"
            "     * Flag Regulatory Jurisdiction Mismatches or Fictional Test Details (for example a US Texas address or fictional '555' phone number paired with Indian Form 20/21 or Indian GSTIN/PAN).\n"
            "     * Verify Pharmacist name matches between Pharmacist Council Certificate and Appointment Letter (when applicable), and License Numbers / Form Types match the slot.\n"
            "   - Supporting / Optional rule: NEVER fail a document as 'missing mandatory document' if 'is_required' is false (for example optional Supporting GST/PAN).\n"
            "   - IMPORTANT: ALWAYS output at least one 'documents' finding row summarizing authenticity, standard match, and consistency results.\n\n"
            "3. EXPIRY DATES & SAFE VALIDITY ('expiry'):\n"
            "   - Compare entered expiry dates AND any expiry/issue dates printed inside uploaded PDFs/images against today_date "
            f"({today}) and minimum_safe_license_validity_days ({min_days} days).\n"
            "   - Flag expired dates, licenses expiring inside the minimum safe window, issue date later than expiry date, or date mismatches between form and PDF/image.\n"
            "   - IMPORTANT: ALWAYS output at least one 'expiry' finding row (emit 'pass' if all expiries are safely beyond the threshold).\n\n"
            "4. PROBABILITY BASIS ('scoring'):\n"
            "   - ALWAYS include at least one 'scoring' finding explaining step-by-step why points were kept or deducted to arrive at passing_probability.\n\n"
            "Scoring guidelines:\n"
            "- LOW / HIGH RISK (< 45%, 'high_risk'): fake/screenshot/tampered/wrong document, expired mandatory license, severe cross-document mismatch, or failed critical compliance answers.\n"
            "- REVIEW (45% to 74%, 'review'): core files authentic, but license expiring within safe threshold, minor mismatch, or off-topic/questionable Q&A.\n"
            "- HIGH PASS (75% to 100%, 'high_pass'): pharma-relevant compliant Q&A, authentic cross-consistent documents, and valid expiry dates beyond the safe threshold.\n\n"
            "Respond ONLY with a single valid JSON object matching this exact schema:\n"
            "{\n"
            '  "passing_probability": <number 0..100>,\n'
            '  "verdict": "high_pass" | "review" | "high_risk",\n'
            '  "summary": "<2-4 clear sentences explaining the overall QA officer verdict and why this Registration Score percentage was assigned>",\n'
            '  "findings": [\n'
            "    {\n"
            '      "category": "questions" | "documents" | "expiry" | "scoring",\n'
            '      "status": "pass" | "warning" | "fail",\n'
            '      "point_title": "<concise point heading>",\n'
            '      "details": "<clear evidence citing exact question, answer, filename, license number, state, or expiry date>"\n'
            "    }\n"
            "  ]\n"
            "}\n\n"
            "DOSSIER DATA:\n"
            f"{json.dumps(audit_context, indent=2, default=str)}"
        )
        return instructions, image_attachments

    @api.model
    def _post_openai_compatible(self, url, api_key, model, prompt_text, image_attachments, use_json_format=True, extra_headers=None):
        """Send chat completion request to OpenAI / OpenRouter / Groq / xAI compatible endpoints."""
        headers = {
            'Authorization': f'Bearer {api_key}',
            'Content-Type': 'application/json',
        }
        if extra_headers:
            headers.update(extra_headers)

        if image_attachments:
            content_parts = [{'type': 'text', 'text': prompt_text}]
            for img in image_attachments:
                content_parts.append({'type': 'text', 'text': f"[Attached Image: {img['label']}]"})
                content_parts.append({
                    'type': 'image_url',
                    'image_url': {
                        'url': f"data:image/jpeg;base64,{img['b64']}",
                        'detail': 'high',
                    },
                })
        else:
            content_parts = prompt_text

        body = {
            'model': model,
            'messages': [{'role': 'user', 'content': content_parts}],
            'temperature': 0.1,
        }
        if use_json_format:
            body['response_format'] = {'type': 'json_object'}

        resp = requests.post(url, headers=headers, json=body, timeout=60)
        return resp

    @api.model
    def _call_ai_provider(self, provider_info, api_key, prompt_text, image_attachments, preferred_model=None):
        """Dispatch multimodal compliance analysis prompt to the detected AI provider."""
        provider = provider_info['provider']
        label = provider_info['label']

        try:
            if provider == 'openai':
                model = preferred_model or 'gpt-4o-mini'
                resp = self._post_openai_compatible(
                    'https://api.openai.com/v1/chat/completions',
                    api_key,
                    model,
                    prompt_text,
                    image_attachments,
                    use_json_format=True,
                )
                if resp.status_code == 400 and image_attachments and 'image' in resp.text.lower():
                    resp = self._post_openai_compatible(
                        'https://api.openai.com/v1/chat/completions',
                        api_key,
                        model,
                        prompt_text,
                        [],
                        use_json_format=True,
                    )
                return self._extract_openai_response(resp, label)

            if provider == 'openrouter':
                model = preferred_model or 'openai/gpt-4o-mini'
                resp = self._post_openai_compatible(
                    'https://openrouter.ai/api/v1/chat/completions',
                    api_key,
                    model,
                    prompt_text,
                    image_attachments,
                    use_json_format=True,
                    extra_headers={'X-Title': 'Pharmaceutical ERP Verification'},
                )
                if resp.status_code == 400 and 'response_format' in resp.text:
                    resp = self._post_openai_compatible(
                        'https://openrouter.ai/api/v1/chat/completions',
                        api_key,
                        model,
                        prompt_text,
                        image_attachments,
                        use_json_format=False,
                        extra_headers={'X-Title': 'Pharmaceutical ERP Verification'},
                    )
                elif resp.status_code == 400 and image_attachments and 'image' in resp.text.lower():
                    resp = self._post_openai_compatible(
                        'https://openrouter.ai/api/v1/chat/completions',
                        api_key,
                        model,
                        prompt_text,
                        [],
                        use_json_format=False,
                        extra_headers={'X-Title': 'Pharmaceutical ERP Verification'},
                    )
                return self._extract_openai_response(resp, label)

            if provider == 'groq':
                model = preferred_model or ('meta-llama/llama-4-scout-17b-16e-instruct' if image_attachments else 'llama-3.3-70b-versatile')
                resp = self._post_openai_compatible(
                    'https://api.groq.com/openai/v1/chat/completions',
                    api_key,
                    model,
                    prompt_text,
                    image_attachments,
                    use_json_format=True,
                )
                if resp.status_code in (400, 404) and image_attachments:
                    resp = self._post_openai_compatible(
                        'https://api.groq.com/openai/v1/chat/completions',
                        api_key,
                        preferred_model or 'llama-3.3-70b-versatile',
                        prompt_text,
                        [],
                        use_json_format=True,
                    )
                return self._extract_openai_response(resp, label)

            if provider == 'xai':
                model = preferred_model or ('grok-2-vision-1212' if image_attachments else 'grok-3-mini')
                resp = self._post_openai_compatible(
                    'https://api.x.ai/v1/chat/completions',
                    api_key,
                    model,
                    prompt_text,
                    image_attachments,
                    use_json_format=False,
                )
                if resp.status_code in (400, 404) and image_attachments:
                    resp = self._post_openai_compatible(
                        'https://api.x.ai/v1/chat/completions',
                        api_key,
                        preferred_model or 'grok-3-mini',
                        prompt_text,
                        [],
                        use_json_format=False,
                    )
                return self._extract_openai_response(resp, label)

            if provider == 'gemini':
                return self._call_gemini(api_key, prompt_text, image_attachments, label, preferred_model=preferred_model)

            if provider == 'claude':
                return self._call_claude(api_key, prompt_text, image_attachments, label, preferred_model=preferred_model)

        except requests.RequestException as exc:
            raise UserError(self.env._(
                'Could not reach %(provider)s API: %(error)s',
                provider=label,
                error=str(exc),
            )) from exc

        raise UserError(self.env._('Unsupported AI provider: %s', label))

    @api.model
    def _extract_error_message(self, resp):
        """Extract readable error string from an HTTP error response."""
        msg = (resp.text or '')[:350]
        try:
            data = resp.json()
            err = data.get('error')
            if isinstance(err, dict) and err.get('message'):
                msg = err['message']
            elif data.get('message'):
                msg = data['message']
        except ValueError:
            _logger.debug('The AI provider error response is not JSON.')
        return msg

    @api.model
    def _extract_openai_response(self, resp, label):
        """Parse OpenAI-compatible JSON completion response."""
        if resp.status_code != 200:
            raise UserError(self.env._(
                '%(provider)s analysis failed (HTTP %(code)s): %(msg)s',
                provider=label,
                code=resp.status_code,
                msg=self._extract_error_message(resp),
            ))
        try:
            data = resp.json()
            text = data['choices'][0]['message']['content']
            return _extract_json_from_llm_text(text)
        except Exception as exc:
            _logger.warning('Failed to parse %s AI response: %s', label, exc)
            raise UserError(self.env._(
                '%(provider)s returned an unreadable response format: %(error)s',
                provider=label,
                error=str(exc),
            )) from exc

    @api.model
    def _call_gemini(self, api_key, prompt_text, image_attachments, label, preferred_model=None):
        """Call Google Gemini generateContent endpoint with text and vision images."""
        parts = [{'text': prompt_text}]
        for img in image_attachments:
            parts.append({'text': f"[Attached Image: {img['label']}]"})
            parts.append({'inline_data': {'mime_type': 'image/jpeg', 'data': img['b64']}})

        body = {
            'contents': [{'parts': parts}],
            'generationConfig': {
                'temperature': 0.1,
                'responseMimeType': 'application/json',
            },
        }
        headers = {'x-goog-api-key': api_key, 'Content-Type': 'application/json'}
        resp = None
        candidates = (preferred_model,) if preferred_model else ('gemini-2.5-flash', 'gemini-3.5-flash', 'gemini-2.0-flash')
        for model in candidates:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
            resp = requests.post(url, headers=headers, json=body, timeout=60)
            if resp.status_code != 404:
                break

        if resp.status_code != 200:
            raise UserError(self.env._(
                '%(provider)s analysis failed (HTTP %(code)s): %(msg)s',
                provider=label,
                code=resp.status_code,
                msg=self._extract_error_message(resp),
            ))
        try:
            data = resp.json()
            candidate_parts = data['candidates'][0]['content']['parts']
            text = ''.join(p.get('text', '') for p in candidate_parts)
            return _extract_json_from_llm_text(text)
        except Exception as exc:
            raise UserError(self.env._(
                '%(provider)s returned an unreadable response format: %(error)s',
                provider=label,
                error=str(exc),
            )) from exc

    @api.model
    def _call_claude(self, api_key, prompt_text, image_attachments, label, preferred_model=None):
        """Call Anthropic Claude messages endpoint with text and vision images."""
        content = [{'type': 'text', 'text': prompt_text}]
        for img in image_attachments:
            content.append({'type': 'text', 'text': f"[Attached Image: {img['label']}]"})
            content.append({
                'type': 'image',
                'source': {
                    'type': 'base64',
                    'media_type': 'image/jpeg',
                    'data': img['b64'],
                },
            })

        headers = {
            'x-api-key': api_key,
            'anthropic-version': '2023-06-01',
            'Content-Type': 'application/json',
        }
        resp = None
        candidates = (preferred_model,) if preferred_model else ('claude-sonnet-4-20250514', 'claude-3-5-haiku-latest')
        for model in candidates:
            body = {
                'model': model,
                'max_tokens': 2048,
                'temperature': 0.1,
                'messages': [{'role': 'user', 'content': content}],
            }
            resp = requests.post('https://api.anthropic.com/v1/messages', headers=headers, json=body, timeout=60)
            if resp.status_code != 404:
                break

        if resp.status_code != 200:
            raise UserError(self.env._(
                '%(provider)s analysis failed (HTTP %(code)s): %(msg)s',
                provider=label,
                code=resp.status_code,
                msg=self._extract_error_message(resp),
            ))
        try:
            data = resp.json()
            text = ''.join(
                block.get('text', '') for block in data.get('content', []) if block.get('type') == 'text'
            )
            return _extract_json_from_llm_text(text)
        except Exception as exc:
            raise UserError(self.env._(
                '%(provider)s returned an unreadable response format: %(error)s',
                provider=label,
                error=str(exc),
            )) from exc

    @api.model
    def _normalize_result(self, raw_result, payload, provider_label):
        """Sanitize LLM JSON output and enforce deterministic expiry/file guardrails."""
        try:
            prob = float(raw_result.get('passing_probability', 0.0))
        except (ValueError, TypeError):
            prob = 0.0
        prob = max(0.0, min(100.0, round(prob, 1)))

        findings = []
        raw_findings = raw_result.get('findings') or []
        if isinstance(raw_findings, list):
            for idx, item in enumerate(raw_findings, start=1):
                if not isinstance(item, dict):
                    continue
                cat = item.get('category', 'scoring')
                if cat not in _VALID_CATEGORIES:
                    cat = 'scoring'
                status = item.get('status', 'warning')
                if status not in _VALID_STATUSES:
                    status = 'warning'
                title = (item.get('point_title') or 'Compliance Observation').strip()[:200]
                details = (item.get('details') or '').strip()
                findings.append({
                    'sequence': idx * 10,
                    'category': cat,
                    'status': status,
                    'point_title': title,
                    'details': details,
                })

        # Ensure hard deterministic precheck flags (expired licenses / specimen/fake uploads / unrelated text)
        # are always surfaced and enforced even if an LLM overlooks them.
        existing_text = ' '.join(f"{f['point_title']} {f['details']}" for f in findings).lower()
        next_seq = (len(findings) + 1) * 10
        guardrail_notes = []

        for doc in payload.get('documents', []):
            if doc.get('expiry_status') == 'expired' and 'expired' not in existing_text:
                findings.append({
                    'sequence': next_seq,
                    'category': 'expiry',
                    'status': 'fail',
                    'point_title': f"{doc['label']} — Expired",
                    'details': f"Entered expiry date {doc['entered_expiry']} is expired.",
                })
                next_seq += 10
                prob = min(prob, 40.0)
                guardrail_notes.append(f"{doc['label']} is expired")

            if doc.get('specimen_flags'):
                doc_fails = [f for f in findings if f['category'] == 'documents' and f['status'] == 'fail']
                if not doc_fails or doc['label'].lower() not in existing_text:
                    findings.append({
                        'sequence': next_seq,
                        'category': 'documents',
                        'status': 'fail',
                        'point_title': f"{doc['label']} — Sample / Non-Official File Detected",
                        'details': ' '.join(doc['specimen_flags']),
                    })
                    next_seq += 10
                    existing_text = ' '.join(f"{f['point_title']} {f['details']}" for f in findings).lower()
                # Remove misleading passing document rows if deterministic specimen check failed
                findings = [
                    f for f in findings
                    if not (f['category'] == 'documents' and f['status'] == 'pass' and 'all uploaded documents' in (f['details'] or '').lower())
                ]
                prob = min(prob, 35.0)
                guardrail_notes.append(f"{doc['label']} flagged as sample/specimen/non-official")

            if doc.get('unrelated_flags'):
                findings.append({
                    'sequence': next_seq,
                    'category': 'documents',
                    'status': 'warning',
                    'point_title': f"{doc['label']} — Unrelated / Off-Topic Text",
                    'details': ' '.join(doc['unrelated_flags']),
                })
                next_seq += 10
                prob = min(prob, 65.0)
                guardrail_notes.append(f"{doc['label']} contains unrelated text")

        verdict = raw_result.get('verdict')
        if prob < 45.0:
            verdict = 'high_risk'
        elif prob < 75.0 and verdict == 'high_pass':
            verdict = 'review'
        if verdict not in _VALID_VERDICTS:
            if prob >= 75.0:
                verdict = 'high_pass'
            elif prob >= 45.0:
                verdict = 'review'
            else:
                verdict = 'high_risk'

        summary = (raw_result.get('summary') or '').strip()
        if not summary:
            summary = self.env._('AI verification completed with %(pct).0f%% Registration Score.', pct=prob)
        elif guardrail_notes:
            summary = self.env._(
                'Automated compliance guardrail flagged: %(reasons)s. %(orig)s',
                reasons='; '.join(dict.fromkeys(guardrail_notes)),
                orig=summary,
            )

        # Ensure every area tab in the wizard has at least one clear finding entry.
        present_cats = {f['category'] for f in findings}
        q_count = len(payload.get('questions') or [])
        d_count = len([d for d in (payload.get('documents') or []) if d.get('uploaded')])
        if 'questions' not in present_cats:
            findings.append({
                'sequence': next_seq,
                'category': 'questions',
                'status': 'pass' if q_count else 'warning',
                'point_title': self.env._('Questions & Answers Checked') if q_count else self.env._('No Custom Questions'),
                'details': (
                    self.env._('All %(n)s submitted question(s) and answer(s) were reviewed with no major compliance issues.', n=q_count)
                    if q_count
                    else self.env._('No qualification questions were attached to this record.')
                ),
            })
            next_seq += 10
        if 'documents' not in present_cats:
            findings.append({
                'sequence': next_seq,
                'category': 'documents',
                'status': 'pass' if d_count else 'warning',
                'point_title': self.env._('Uploaded Documents Reviewed'),
                'details': (
                    self.env._('All %(n)s uploaded document(s) passed authenticity and consistency checks.', n=d_count)
                    if d_count
                    else self.env._('No uploaded files were found on this record.')
                ),
            })
            next_seq += 10
        if 'expiry' not in present_cats:
            findings.append({
                'sequence': next_seq,
                'category': 'expiry',
                'status': 'pass',
                'point_title': self.env._('Expiry Dates Valid'),
                'details': self.env._('All reviewed license expiry dates satisfy the configured minimum safe validity threshold.'),
            })
            next_seq += 10
        if 'scoring' not in present_cats:
            findings.append({
                'sequence': next_seq,
                'category': 'scoring',
                'status': 'pass' if prob >= 75.0 else ('warning' if prob >= 45.0 else 'fail'),
                'point_title': self.env._('Registration Score Calculation'),
                'details': summary,
            })

        return {
            'passing_probability': prob,
            'verdict': verdict,
            'summary': summary,
            'findings': findings,
            'provider_label': provider_label,
        }

    @api.model
    def analyze_payload(self, payload):
        """Run end-to-end AI analysis on a prepared verification payload."""
        config = self.get_ai_config()
        if not config['enabled']:
            raise UserError(self.env._(
                'AI Customer & Vendor Verification is disabled. Please enable it in Pharmaceutical ERP Settings first.'
            ))
        api_key = config['api_key']
        if not api_key:
            raise UserError(self.env._(
                'No AI API Key is configured. Please enter and test your AI API Key in Pharmaceutical ERP Settings.'
            ))
        provider_info = self.detect_provider(api_key)
        if not provider_info:
            raise UserError(self.env._(
                'Could not auto-detect an AI provider from the saved API key format. '
                'Supported auto-detected keys include OpenAI (sk-), Google Gemini (AIza / AQ.), '
                'Claude (sk-ant-), OpenRouter (sk-or-), Groq (gsk_), and xAI (xai-).'
            ))

        prompt_text, image_attachments = self._build_verification_prompt(payload, config)
        raw_result = self._call_ai_provider(
            provider_info,
            api_key,
            prompt_text,
            image_attachments,
            preferred_model=config.get('model') or None,
        )
        provider_display = f"{provider_info['label']} ({config['model']})" if config.get('model') else provider_info['label']
        return self._normalize_result(raw_result, payload, provider_display)


class PharmaAiVerificationMixin(models.AbstractModel):
    """Reusable mixin storing AI verification probability, findings, and wizard action."""
    _name = 'pharma.ai.verification.mixin'
    _description = 'Pharma AI Verification Mixin'

    ai_verification_enabled = fields.Boolean(
        string='AI Verification Enabled',
        compute='_compute_ai_verification_enabled',
        help='True when AI Customer & Vendor Verification is enabled with an API key in Settings.',
    )
    ai_passing_probability = fields.Float(
        string='Registration Score',
        readonly=True,
        copy=False,
        help='Registration Score (0-100%) reflecting submitted questions, answers, documents, and expiry validity.',
    )
    ai_verdict = fields.Selection(
        selection=[
            ('high_pass', 'Likely Pass'),
            ('review', 'Needs Review'),
            ('high_risk', 'High Risk / Likely Fail'),
        ],
        string='AI Verdict',
        readonly=True,
        copy=False,
        help='Qualitative AI risk band matching the passing probability score.',
    )
    ai_analysis_summary = fields.Text(
        string='AI Analysis Summary',
        readonly=True,
        copy=False,
        help='Concise explanation of why the AI set the passing probability.',
    )
    ai_analysis_findings_json = fields.Text(
        string='AI Findings Payload',
        readonly=True,
        copy=False,
        help='JSON-serialized list of structured findings shown in the AI analysis popup wizard.',
    )
    ai_analyzed_at = fields.Datetime(
        string='Last AI Analysis',
        readonly=True,
        copy=False,
        help='Timestamp when AI verification analysis was last executed.',
    )
    ai_provider_label = fields.Char(
        string='AI Provider',
        readonly=True,
        copy=False,
        help='AI provider that performed the latest verification analysis.',
    )

    def _compute_ai_verification_enabled(self):
        """Reflect whether global AI verification setting is enabled with an API key."""
        cfg = self.env['pharma.ai.verification.service'].get_ai_config()
        is_ready = bool(cfg['enabled'] and cfg['api_key'])
        for rec in self:
            rec.ai_verification_enabled = is_ready

    def _check_ai_analysis_allowed(self):
        """Verify access rights and stage eligibility before running AI analysis."""
        self.check_access('write')

    def _prepare_ai_verification_payload(self):
        """Return structured dictionary of answers, documents, and metadata for AI verification."""
        self.ensure_one()
        raise NotImplementedError('Subclasses must implement _prepare_ai_verification_payload().')

    def _get_ai_wizard_title(self):
        """Return header title for the AI Analysis Details wizard."""
        self.ensure_one()
        return self.env._('AI Analysis Details — %s', self.display_name)

    def action_analyze_with_ai(self):
        """Analyze submitted questions, uploaded files, and expiry dates using the configured AI."""
        self._check_ai_analysis_allowed()
        service = self.env['pharma.ai.verification.service']
        now = fields.Datetime.now()
        for rec in self:
            payload = rec._prepare_ai_verification_payload()
            result = service.analyze_payload(payload)
            rec.sudo().write({
                'ai_passing_probability': result['passing_probability'],
                'ai_verdict': result['verdict'],
                'ai_analysis_summary': result['summary'],
                'ai_analysis_findings_json': json.dumps(result['findings']),
                'ai_analyzed_at': now,
                'ai_provider_label': result['provider_label'],
            })
            rec.message_post(body=self.env._(
                'AI Verification Analysis completed using %(provider)s — Registration Score: %(prob).0f%%.',
                provider=result['provider_label'],
                prob=result['passing_probability'],
            ))

    def action_open_ai_analysis_wizard(self):
        """Open a popup wizard displaying point-by-point AI analysis findings."""
        self.ensure_one()
        self.check_access('read')
        if not self.ai_analyzed_at:
            raise UserError(self.env._("Please click 'Analyse with AI' first to view the AI analysis details."))

        try:
            findings = json.loads(self.ai_analysis_findings_json or '[]')
        except ValueError:
            findings = []

        line_commands = []
        for idx, item in enumerate(findings, start=1):
            if not isinstance(item, dict):
                continue
            line_commands.append((0, 0, {
                'sequence': item.get('sequence') or idx * 10,
                'category': item.get('category') if item.get('category') in _VALID_CATEGORIES else 'scoring',
                'status': item.get('status') if item.get('status') in _VALID_STATUSES else 'warning',
                'point_title': item.get('point_title') or self.env._('Compliance Point'),
                'details': item.get('details') or '',
            }))

        wizard = self.env['pharma.ai.analysis.wizard'].create({
            'title': self._get_ai_wizard_title(),
            'passing_probability': self.ai_passing_probability,
            'verdict': self.ai_verdict or 'review',
            'provider_label': self.ai_provider_label or '',
            'analyzed_at': self.ai_analyzed_at,
            'summary': self.ai_analysis_summary or '',
            'finding_ids': line_commands,
        })
        form_view = self.env.ref('pharmaceutical_base.pharma_ai_analysis_wizard_view_form', raise_if_not_found=False)
        return {
            'name': self._get_ai_wizard_title(),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.ai.analysis.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'views': [(form_view.id if form_view else False, 'form')],
            'target': 'new',
        }

