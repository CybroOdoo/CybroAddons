# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
#############################################################################
from urllib.parse import quote
from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestWhatsappRedirect(TransactionCase):
    """Test cases for whatsapp redirect."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Partner',
            'phone': '+1234567890',
        })

    def test_res_partner_action_send_msg(self):
        """Test opening WhatsApp wizard."""
        action = self.partner.action_send_msg()

        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['name'], 'Whatsapp Message')
        self.assertEqual(
            action['res_model'],
            'whatsapp.send.message'
        )
        self.assertEqual(action['view_mode'], 'form')
        self.assertNotIn('view_type', action)
        self.assertEqual(action['target'], 'new')

        self.assertEqual(
            action['context']['default_user_id'],
            self.partner.id
        )

    def test_whatsapp_send_message_wizard_creation(self):
        """Test wizard creation."""
        wizard = self.env['whatsapp.send.message'].create({
            'user_id': self.partner.id,
            'message': 'Test message for WhatsApp',
        })

        self.assertEqual(wizard.user_id, self.partner)
        self.assertEqual(wizard.mobile, self.partner.phone)

        self.assertEqual(
            wizard.message,
            'Test message for WhatsApp'
        )

    def test_whatsapp_send_message_action_send_message(self):
        """Test WhatsApp URL generation."""
        message = 'Hello World'

        wizard = self.env['whatsapp.send.message'].create({
            'user_id': self.partner.id,
            'message': message,
        })

        action = wizard.action_send_message()

        expected_url = (
            "https://api.whatsapp.com/send?"
            f"phone=+1234567890&text={quote(message)}"
        )

        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['url'], expected_url)
        self.assertEqual(action['target'], 'new')

    def test_whatsapp_send_message_with_spaces(self):
        """Test message with spaces."""
        message = 'Hello World from Odoo'

        wizard = self.env['whatsapp.send.message'].create({
            'user_id': self.partner.id,
            'message': message,
        })

        action = wizard.action_send_message()

        expected_url = (
            "https://api.whatsapp.com/send?"
            f"phone=+1234567890&text={quote(message)}"
        )

        self.assertEqual(action['url'], expected_url)

    def test_whatsapp_send_message_special_characters(self):
        """Test URL encoding of special characters and newlines."""
        message = 'Hello & World!\nPrice: 100% #1? a=b'

        wizard = self.env['whatsapp.send.message'].create({
            'user_id': self.partner.id,
            'message': message,
        })

        action = wizard.action_send_message()

        expected_url = (
            "https://api.whatsapp.com/send?"
            f"phone=+1234567890&text={quote(message)}"
        )
        self.assertEqual(action['url'], expected_url)

    def test_whatsapp_send_message_validation(self):
        """Test error handling when phone or message is blank."""
        partner_no_phone = self.env['res.partner'].create({'name': 'No Phone'})
        wizard = self.env['whatsapp.send.message'].create({
            'user_id': partner_no_phone.id,
            'message': '   ',
        })

        with self.assertRaises(UserError):
            wizard.action_send_message()

        wizard.mobile = '+1987654321'
        self.assertEqual(partner_no_phone.phone, '+1987654321')

        with self.assertRaises(UserError):
            wizard.action_send_message()

        wizard.message = 'Valid message'
        action = wizard.action_send_message()
        self.assertEqual(
            action['url'],
            f"https://api.whatsapp.com/send?phone=+1987654321&text={quote('Valid message')}",
        )

    def test_whatsapp_wizard_form_context(self):
        """Test opening wizard via Form with default_user_id context."""
        with Form(
            self.env['whatsapp.send.message'].with_context(default_user_id=self.partner.id)
        ) as wizard_form:
            self.assertEqual(wizard_form.user_id, self.partner)
            self.assertEqual(wizard_form.mobile, '+1234567890')
            wizard_form.message = 'Form test'
            wizard = wizard_form.save()

        action = wizard.action_send_message()
        self.assertEqual(
            action['url'],
            f"https://api.whatsapp.com/send?phone=+1234567890&text={quote('Form test')}",
        )

    def test_partner_form_view_button_box(self):
        """Test partner form view adds button inside button_box without nesting."""
        view = self.env['res.partner'].get_view(
            view_id=self.env.ref('base.view_partner_form').id,
            view_type='form',
        )
        arch = etree.fromstring(view['arch'])
        button_boxes = arch.xpath("//div[@name='button_box']")
        self.assertEqual(len(button_boxes), 1)
        whatsapp_buttons = arch.xpath("//div[@name='button_box']/button[@name='action_send_msg']")
        self.assertEqual(len(whatsapp_buttons), 1)