# -*- coding: utf-8 -*-
###############################################################################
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
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import hmac
import json
import logging

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request

_logger = logging.getLogger(__name__)


class SmartLeadCaptureController(http.Controller):
    """Receive Google Form submissions and turn them into CRM leads."""

    @http.route('/webhook/google-form', type='http', auth='public',
                csrf=False, methods=['POST'])
    def google_form_webhook(self, **kwargs):
        """Create or update a lead from the JSON body of the request.

        The caller must send the configured secret in the
        ``X-Webhook-Token`` header (or the ``token`` query parameter).
        """
        if not self._is_authorized():
            return self._respond(
                {'status': 'error', 'message': 'Invalid or missing token'},
                403)

        raw_data = request.httprequest.get_data(as_text=True)
        if not raw_data.strip():
            return self._log_and_respond(
                raw_data, {'status': 'error',
                           'message': 'Empty request body'}, 400)
        try:
            payload = json.loads(raw_data)
        except ValueError:
            return self._log_and_respond(
                raw_data, {'status': 'error',
                           'message': 'Invalid JSON format'}, 400)
        if not isinstance(payload, dict):
            return self._log_and_respond(
                raw_data, {'status': 'error',
                           'message': 'JSON object expected'}, 400)

        try:
            with request.env.cr.savepoint():
                result = request.env['crm.lead'].sudo().slc_process_webhook(
                    payload)
        except ValidationError as error:
            return self._log_and_respond(
                raw_data, {'status': 'error', 'message': str(error)}, 400)
        except Exception:
            _logger.exception('Smart Lead Capture webhook failed')
            return self._log_and_respond(
                raw_data, {'status': 'error',
                           'message': 'Internal server error'}, 500)
        return self._log_and_respond(raw_data, result, 200)

    def _is_authorized(self):
        secret = request.env['ir.config_parameter'].sudo().get_param(
            'smart_lead_capture.webhook_secret')
        if not secret:
            _logger.warning('Webhook secret is not configured')
            return False
        provided = (
            request.httprequest.headers.get('X-Webhook-Token')
            or request.httprequest.args.get('token', '')
        )
        return hmac.compare_digest(secret.encode(), provided.encode())

    def _log_and_respond(self, raw_data, data, status):
        # The webhook is called by an anonymous (public) caller, who has no
        # access rights on the log model, so the log is written with sudo().
        request.env['slc.webhook.log'].sudo().create({
            'name': 'Google Form submission',
            'status': 'success' if status == 200 else 'error',
            'action': data.get('action', 'none'),
            'lead_id': data.get('lead_id'),
            'remote_ip': request.httprequest.remote_addr,
            'message': data.get('message'),
            'payload': raw_data,
        })
        return self._respond(data, status)

    @staticmethod
    def _respond(data, status):
        return request.make_json_response(data, status=status)
