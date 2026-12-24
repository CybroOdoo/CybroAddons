# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
#############################################################################

import requests
from requests.exceptions import RequestException
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.urls import urljoin

WHATSAPP_SEND_URL = "https://api.apichat.io/v1/sendText"


class SurveyWhatsapp(models.TransientModel):
    """ Share content to multiple WhatsApp numbers."""
    _name = 'survey.whatsapp'
    _description = "Survey WhatsApp"

    partner_ids = fields.Many2many('res.partner',
                                   string="Recipient",
                                   required=True,
                                   help="Recipients for WhatsApp message")
    message = fields.Text(default="Dear Participants, we are conducting a "
                                  "survey and your response would be "
                                  "appreciated. Please answer the following "
                                  "survey.",
                          required=True,
                          help="Message body for WhatsApp message")
    survey_start_url = fields.Char('Survey URL',
                                   compute='_compute_survey_start_url',
                                   required=True,
                                   help="URL for starting the survey")
    answer_dead_line = fields.Date(string="Answer Deadline",
                                   required=True,
                                   help="Deadline for getting answers")
    survey_id = fields.Many2one('survey.survey',
                                required=True,
                                help="Survey to share")

    @api.depends('survey_id')
    def _compute_survey_start_url(self):
        """Automatically fill URL of survey"""
        for invite in self:
            invite.survey_start_url = urljoin(
                invite.survey_id.get_base_url(),
                invite.survey_id.get_start_url()) if invite.survey_id else False

    def _get_whatsapp_number(self, partner):
        """Return the partner phone in international format (digits only,
        with country code), as required by WhatsApp. Numbers saved without
        a country code (e.g. '8075029228') would otherwise be accepted by
        the API but never delivered."""
        phone = partner.phone.strip()
        digits = ''.join(filter(str.isdigit, phone))
        if phone.startswith('+'):
            return digits
        if digits.startswith('00'):
            return digits[2:]
        country = partner.country_id
        if not country or not country.phone_code:
            raise UserError(self.env._(
                "The phone number of %(partner)s has no country code. Please "
                "save it in international format (e.g. +91 80750 29228) or "
                "set a country on the contact.",
                partner=partner.display_name))
        code = str(country.phone_code)
        national = digits.lstrip('0')
        if digits.startswith(code) and len(national) > 10:
            return digits
        return code + national

    def action_send_msg(self):
        """Send the survey link to the WhatsApp number of every recipient."""
        self.ensure_one()
        config = self.env['configuration.manager'].search(
            [('state', '=', 'verified')], limit=1)
        if not config:
            raise UserError(self.env._(
                "No verified WhatsApp configuration found. Please add and "
                "authenticate one in the WhatsApp Configurator app."))
        missing_phone = self.partner_ids.filtered(lambda p: not p.phone)
        if missing_phone:
            raise UserError(self.env._(
                "These recipients have no phone number: %(partners)s",
                partners=", ".join(missing_phone.mapped('display_name'))))
        # Validate every number before sending anything, so a bad number
        # does not leave the survey shared with only part of the recipients.
        numbers = {partner: self._get_whatsapp_number(partner)
                   for partner in self.partner_ids}
        headers = {
            "client-id": config.instance,
            "token": config.token,
        }
        # Keep the URL on its own line so WhatsApp detects it as a link
        sent_message = "%s\n\n%s\n\nPlease answer before %s" % (
            self.message, self.survey_start_url, self.answer_dead_line)
        for partner, number in numbers.items():
            try:
                response = requests.post(
                    WHATSAPP_SEND_URL, timeout=30, headers=headers,
                    json={"number": number, "text": sent_message})
            except RequestException as e:
                raise UserError(self.env._(
                    "Could not reach WhatsApp API: %s", e)) from e
            if not response.ok:
                raise UserError(self.env._(
                    "WhatsApp API error for %(partner)s (HTTP %(code)s): "
                    "%(body)s",
                    partner=partner.display_name,
                    code=response.status_code,
                    body=response.text[:500]))
            self.env['whatsapp.message'].create({
                'status': 'sent',
                'from_user': self.env.user.id,
                'to_user': number,
                'body': sent_message,
            })
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': self.env._(
                    "Survey shared with %s recipient(s) on WhatsApp.",
                    len(numbers)),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
