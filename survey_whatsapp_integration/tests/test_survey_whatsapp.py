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

from unittest.mock import MagicMock, patch
from requests.exceptions import ConnectionError as RequestsConnectionError
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSurveyWhatsapp(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.survey = cls.env['survey.survey'].create({
            'title': 'Customer Feedback',
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'Survey Recipient',
            'phone': '+91 98765-43210',
        })
        cls.env['configuration.manager'].create({
            'instance': 'instance-1',
            'token': 'token-1',
            'state': 'verified',
        })
        cls.wizard = cls.env['survey.whatsapp'].create({
            'survey_id': cls.survey.id,
            'partner_ids': [cls.partner.id],
            'answer_dead_line': '2026-12-31',
        })

    def test_compute_survey_start_url(self):
        self.assertEqual(
            self.wizard.survey_start_url,
            self.survey.get_base_url() + self.survey.get_start_url())

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_logs_message(self, mock_post):
        mock_post.return_value = MagicMock(ok=True)

        action = self.wizard.action_send_msg()

        payload = mock_post.call_args.kwargs['json']
        self.assertEqual(payload['number'], '919876543210')
        self.assertIn(self.wizard.survey_start_url, payload['text'])
        message = self.env['whatsapp.message'].search(
            [('to_user', '=', '919876543210')])
        self.assertEqual(message.status, 'sent')
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(action['params']['type'], 'success')

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_api_error_raises(self, mock_post):
        mock_post.return_value = MagicMock(ok=False, status_code=401,
                                           text='unauthorized')

        with self.assertRaises(UserError):
            self.wizard.action_send_msg()

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_connection_error_raises(self, mock_post):
        mock_post.side_effect = RequestsConnectionError('timeout')

        with self.assertRaises(UserError):
            self.wizard.action_send_msg()
        self.assertFalse(self.env['whatsapp.message'].search(
            [('to_user', '=', '919876543210')]))

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_partner_without_phone_raises(self, mock_post):
        self.partner.phone = False

        with self.assertRaises(UserError):
            self.wizard.action_send_msg()
        mock_post.assert_not_called()

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_without_verified_configuration_raises(self, mock_post):
        self.env['configuration.manager'].search([]).state = 'draft'

        with self.assertRaises(UserError):
            self.wizard.action_send_msg()
        mock_post.assert_not_called()

    def _number(self, phone, country=None):
        self.partner.write({'phone': phone,
                            'country_id': country and country.id})
        return self.wizard._get_whatsapp_number(self.partner)

    def test_whatsapp_number_formats(self):
        india = self.env.ref('base.in')
        self.assertEqual(self._number('+91 80750 29228'), '918075029228')
        self.assertEqual(self._number('0091 8075029228'), '918075029228')
        self.assertEqual(self._number('8075029228', india), '918075029228')
        self.assertEqual(self._number('08075029228', india), '918075029228')
        self.assertEqual(self._number('918075029228', india), '918075029228')

    def test_whatsapp_number_without_country_code_raises(self):
        with self.assertRaises(UserError):
            self._number('8075029228')

    @patch('odoo.addons.survey_whatsapp_integration.wizard.survey_whatsapp.requests.post')
    def test_action_send_msg_invalid_number_sends_nothing(self, mock_post):
        other = self.env['res.partner'].create({'name': 'No Code',
                                                'phone': '8075029228'})
        self.wizard.partner_ids = [(4, other.id)]

        with self.assertRaises(UserError):
            self.wizard.action_send_msg()
        mock_post.assert_not_called()
