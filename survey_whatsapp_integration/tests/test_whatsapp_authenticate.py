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

from unittest.mock import patch, MagicMock
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import ValidationError


@tagged('post_install', '-at_install')
class TestWhatsappAuthenticate(TransactionCase):
    """Test cases for the WhatsApp Authentication wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.config_manager = cls.env['configuration.manager'].create({
            'instance': 'test_instance',
            'token': 'test_token'
        })
        mock_response = MagicMock()
        mock_response.json.return_value = {'is_connected': True}
        with patch('odoo.addons.survey_whatsapp_integration.wizard.whatsapp_authenticate.requests.get',
                   return_value=mock_response):
            cls.wizard = cls.env['whatsapp.authenticate'].create({
                'configuration_manager_id': cls.config_manager.id
            })
        cls.config_manager.state = 'draft'

    @patch('odoo.addons.survey_whatsapp_integration.wizard.whatsapp_authenticate.requests.get')
    def test_check_active_connected(self, mock_get):
        """Test _check_active when WhatsApp is connected."""
        mock_get.return_value = MagicMock(**{'json.return_value': {'is_connected': True}})

        self.wizard._check_active()

        self.assertEqual(self.config_manager.state, 'verified')

    @patch('odoo.addons.survey_whatsapp_integration.wizard.whatsapp_authenticate.requests.get')
    def test_check_active_no_status_raises(self, mock_get):
        """Test _check_active raises when the API returns no status."""
        mock_get.return_value = MagicMock(**{'json.return_value': {}})

        with self.assertRaises(ValidationError) as cm:
            self.wizard._check_active()

        self.assertIn("WhatsApp is not connected yet", str(cm.exception))

    @patch('odoo.addons.survey_whatsapp_integration.wizard.whatsapp_authenticate.requests.get')
    def test_check_active_not_connected_raises(self, mock_get):
        """Test _check_active raises and keeps draft when not connected."""
        mock_get.return_value = MagicMock(**{'json.return_value': {'is_connected': False}})
        self.config_manager.state = 'draft'

        with self.assertRaises(ValidationError):
            self.wizard._check_active()
        self.assertEqual(self.config_manager.state, 'draft')
