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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestConfigurationManager(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.configuration = cls.env['configuration.manager'].sudo().create({
            'instance': 'instance-1',
            'token': 'token-1',
        })

    def test_action_authenticate_returns_qr_wizard(self):
        response = MagicMock()
        response.status_code = 200
        response.text = 'ok'
        response.json.return_value = {'qr': 'data:image/png;base64,QUJD'}

        with patch('requests.get', return_value=response):
            result = self.configuration.action_authenticate()

        self.assertEqual(result['type'], 'ir.actions.act_window')
        self.assertEqual(result['res_model'], 'whatsapp.authenticate')
        self.assertEqual(result['context']['default_qrcode'], 'QUJD')

    def test_action_authenticate_returns_connected_notification(self):
        response = MagicMock()
        response.status_code = 200
        response.text = 'ok'
        response.json.return_value = {'is_connected': True}

        with patch('requests.get', return_value=response):
            result = self.configuration.action_authenticate()

        self.assertEqual(result['type'], 'ir.actions.client')
        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(result['params']['type'], 'success')

    def test_action_authenticate_invalid_status_raises(self):
        response = MagicMock()
        response.status_code = 400
        response.text = 'bad request'
        response.json.return_value = {}

        with patch('requests.get', return_value=response):
            with self.assertRaises(Exception):
                self.configuration.action_authenticate()

    def test_action_authenticate_client_not_found(self):
        response = MagicMock()
        response.status_code = 200
        response.text = 'Client not found.'

        with patch('requests.get', return_value=response):
            result = self.configuration.action_authenticate()

        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(result['params']['type'], 'danger')
        response.json.assert_not_called()

    def test_display_notification_returns_action(self):
        result = self.configuration.display_notification('success', 'Connected')
        self.assertEqual(result['type'], 'ir.actions.client')
        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(result['params']['message'], 'Connected')

    def test_open_authenticate_wizard_returns_action(self):
        result = self.configuration.open_authenticate_wizard('QRCODE')
        self.assertEqual(result['type'], 'ir.actions.act_window')
        self.assertEqual(result['res_model'], 'whatsapp.authenticate')
        self.assertEqual(result['context']['default_qrcode'], 'QRCODE')
