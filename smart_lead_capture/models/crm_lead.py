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
import logging
import re
from urllib.parse import urlparse

import requests
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_amount

_logger = logging.getLogger(__name__)

TWILIO_MESSAGES_URL = (
    'https://api.twilio.com/2010-04-01/Accounts/%s/Messages.json')

PAYLOAD_LABELS = {
    'full_name': 'Name',
    'email': 'Email',
    'phone': 'Phone',
    'company': 'Company',
    'product_interest': 'Product Interest',
    'budget': 'Budget',
    'message': 'Message',
}


class CrmLead(models.Model):
    """Extend CRM leads with webhook capture, notifications and sync."""
    _inherit = 'crm.lead'

    lead_source_channel = fields.Selection(
        [('manual', 'Manual'),
         ('google_form', 'Google Form'),
         ('webhook', 'Webhook')],
        default='manual',
        help='Identifies how this lead was created',
    )

    # ------------------------------------------------------------------
    # ORM overrides
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._trigger_outbound_webhook(event='lead.created')
        return records

    def write(self, vals):
        result = super().write(vals)
        self._trigger_outbound_webhook(event='lead.updated')
        return result

    # ------------------------------------------------------------------
    # Inbound webhook processing
    # ------------------------------------------------------------------
    @api.model
    def slc_process_webhook(self, payload):
        """Create or update a lead from a Google Form submission.

        :param dict payload: submitted form data
        :return: dict describing the outcome
        :raises ValidationError: if the payload carries no identity data
        """
        payload = {
            str(key): str(value).strip()
            for key, value in payload.items() if value is not None
        }
        email = payload.get('email', '')
        phone = payload.get('phone', '')
        if not (email or phone or payload.get('full_name')):
            raise ValidationError(self.env._(
                'At least one of email, phone, or full_name is required'))

        lead, matched_by = self._slc_find_existing_lead(email, phone)
        if lead:
            lead._slc_update_from_payload(payload)
            return {
                'status': 'success',
                'action': 'updated',
                'matched_by': matched_by,
                'message': 'Existing lead found by %s and updated' % matched_by,
                'lead_id': lead.id,
                'lead_name': lead.name,
            }

        lead = self._slc_create_from_payload(payload)
        lead.send_lead_email_notification()
        lead.send_whatsapp_notification()
        return {
            'status': 'success',
            'action': 'created',
            'message': 'New lead created successfully',
            'lead_id': lead.id,
            'lead_name': lead.name,
            'assigned_to': lead.user_id.name or None,
        }

    @api.model
    def _slc_find_existing_lead(self, email, phone):
        """Return (lead, matched_by) searching by email, phone then mobile."""
        if email:
            lead = self.search([('email_from', '=', email)], limit=1)
            if lead:
                return lead, 'email'
        if phone:
            numbers = list({phone, re.sub(r'[\s-]', '', phone)})
            lead = self.search([('phone', 'in', numbers)], limit=1)
            if lead:
                return lead, 'phone'
            lead = self.search([('mobile', 'in', numbers)], limit=1)
            if lead:
                return lead, 'mobile'
        return self.browse(), None

    @api.model
    def _slc_get_default_salesperson(self):
        """Return the configured default salesperson (res.users) or empty."""
        user_id = self.env['ir.config_parameter'].sudo().get_param(
            'smart_lead_capture.default_salesperson_id')
        if not user_id or not user_id.isdigit():
            return self.env['res.users']
        return self.env['res.users'].browse(int(user_id)).exists()

    @api.model
    def _slc_parse_amount(self, value):
        """Convert text such as '$1,500.50' to a float, or None."""
        cleaned = re.sub(r'[^\d.\-]', '', value or '')
        try:
            return float(cleaned)
        except ValueError:
            return None

    @api.model
    def _slc_create_from_payload(self, payload):
        full_name = payload.get('full_name', '')
        email = payload.get('email', '')
        product = payload.get('product_interest', '')
        name = full_name or self.env._('New Lead from Google Form')
        if product:
            name = '%s - %s' % (name, product)
        vals = {
            'name': name,
            'contact_name': full_name,
            'email_from': email,
            'phone': payload.get('phone', ''),
            'partner_name': payload.get('company', ''),
            'description': self._slc_build_description(payload),
            'type': 'opportunity',
            'lead_source_channel': 'google_form',
        }
        if email:
            partner = self.env['res.partner'].search(
                [('email', '=', email)], limit=1)
            if partner:
                vals['partner_id'] = partner.id
        salesperson = self._slc_get_default_salesperson()
        if salesperson:
            vals['user_id'] = salesperson.id
        amount = self._slc_parse_amount(payload.get('budget'))
        if amount is not None:
            vals['expected_revenue'] = amount
        return self.create(vals)

    def _slc_update_from_payload(self, payload):
        """Complete a lead with new submission data, never overwriting."""
        self.ensure_one()
        vals = {}
        if payload.get('email') and not self.email_from:
            vals['email_from'] = payload['email']
        if payload.get('phone') and not self.phone:
            vals['phone'] = payload['phone']
        if payload.get('company') and not self.partner_name:
            vals['partner_name'] = payload['company']
        if payload.get('message'):
            vals['description'] = (
                Markup(self.description or '')
                + Markup('<p>--- New submission ---</p><p>%s</p>')
                % payload['message']
            )
        amount = self._slc_parse_amount(payload.get('budget'))
        if amount is not None:
            vals['expected_revenue'] = amount
        if vals:
            self.write(vals)

    @api.model
    def _slc_build_description(self, payload):
        """Return an escaped HTML table with the submitted data."""
        labels = dict(PAYLOAD_LABELS)
        for key in payload:
            labels.setdefault(key, key.replace('_', ' ').title())
        rows = Markup('').join(
            Markup('<tr><td><b>%s</b></td><td>%s</td></tr>')
            % (label, payload[key])
            for key, label in labels.items() if payload.get(key)
        )
        return (
            Markup('<p><b>Google Form Submission</b></p>'
                   '<table class="table table-sm">%s</table>') % rows
        )

    # ------------------------------------------------------------------
    # Notifications
    # ------------------------------------------------------------------
    def send_lead_email_notification(self):
        """Notify the assigned salesperson about the lead by email."""
        template = self.env.ref(
            'smart_lead_capture.mail_template_lead_assigned',
            raise_if_not_found=False)
        for lead in self:
            partner = lead.user_id.partner_id
            if not template or not partner.email:
                _logger.warning(
                    'Email notification skipped: no salesperson email '
                    'on lead %s', lead.id)
                continue
            lead.message_notify(
                partner_ids=partner.ids,
                subject=template._render_field('subject', lead.ids)[lead.id],
                body=template._render_field('body_html', lead.ids)[lead.id],
            )

    def send_whatsapp_notification(self):
        """Send a WhatsApp notification through Twilio for each lead."""
        icp = self.env['ir.config_parameter'].sudo()
        account_sid = icp.get_param('smart_lead_capture.twilio_account_sid')
        auth_token = icp.get_param('smart_lead_capture.twilio_auth_token')
        from_number = icp.get_param('smart_lead_capture.twilio_whatsapp_from')
        to_number = icp.get_param('smart_lead_capture.whatsapp_notify_number')
        if not all([account_sid, auth_token, from_number, to_number]):
            _logger.warning(
                'WhatsApp notification skipped: Twilio is not configured')
            return
        for lead in self:
            body = (
                'New Lead Captured!\n\n'
                'Name: %(name)s\n'
                'Email: %(email)s\n'
                'Phone: %(phone)s\n'
                'Company: %(company)s\n'
                'Budget: %(budget)s\n'
                'Assigned to: %(user)s\n'
                'Source: %(source)s'
            ) % {
                'name': lead.contact_name or lead.name,
                'email': lead.email_from or 'N/A',
                'phone': lead.phone or 'N/A',
                'company': lead.partner_name or 'N/A',
                'budget': format_amount(
                    self.env, lead.expected_revenue, lead.company_currency),
                'user': lead.user_id.name or 'Unassigned',
                'source': dict(self._fields['lead_source_channel'].selection)
                .get(lead.lead_source_channel, 'Unknown'),
            }
            self._slc_send_twilio_whatsapp(
                account_sid, auth_token, from_number, to_number, body, lead)

    def _slc_send_twilio_whatsapp(self, account_sid, auth_token,
                                  from_number, to_number, body, lead):
        """Post one message to the Twilio API, logging any failure."""
        try:
            response = requests.post(
                TWILIO_MESSAGES_URL % account_sid,
                data={'From': from_number, 'To': to_number, 'Body': body},
                auth=(account_sid, auth_token),
                timeout=10,
            )
            response.raise_for_status()
            _logger.info('WhatsApp notification sent for lead %s', lead.id)
        except requests.RequestException as error:
            _logger.error(
                'WhatsApp notification failed for lead %s: %s',
                lead.id, error)

    # ------------------------------------------------------------------
    # Outbound webhook
    # ------------------------------------------------------------------
    def _trigger_outbound_webhook(self, event='lead.saved'):
        """POST the lead data to the configured outbound webhook URL."""
        url = self.env['ir.config_parameter'].sudo().get_param(
            'smart_lead_capture.outbound_webhook_url')
        if not url:
            return
        if urlparse(url).scheme not in ('http', 'https'):
            _logger.warning('Outbound webhook URL invalid, skipping: %s', url)
            return
        for lead in self:
            self._slc_post_webhook(url, {
                'event': event,
                'lead_id': lead.id,
                'name': lead.name or '',
                'type': lead.type or 'lead',
                'stage': lead.stage_id.name or None,
                'probability': lead.probability,
                'expected_revenue': lead.expected_revenue,
                'contact_name': lead.contact_name or '',
                'email_from': lead.email_from or '',
                'phone': lead.phone or '',
                'partner_name': lead.partner_name or '',
                'user_name': lead.user_id.name or None,
                'team_name': lead.team_id.name or None,
                'source_channel': lead.lead_source_channel or '',
                'write_date': str(lead.write_date or ''),
            }, lead.id)

    def _slc_post_webhook(self, url, payload, lead_id):
        """Deliver one payload to the external endpoint, logging failures."""
        try:
            response = requests.post(url, json=payload, timeout=5)
            _logger.info(
                'Outbound webhook delivered for lead %s: HTTP %s',
                lead_id, response.status_code)
        except requests.RequestException as error:
            _logger.error(
                'Outbound webhook failed for lead %s: %s', lead_id, error)
