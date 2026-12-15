# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.settings = cls.env['res.config.settings'].create({
            'is_email': False,
        })

        cls.mail_group = cls.env.ref(
            'all_in_one_announcements.announcement_group_manager'
        )
        cls.manager = cls.env['res.users'].create({
            'name': 'Announcement Manager',
            'login': 'announcement_manager',
            'email': 'manager@example.com',
            'group_ids': [(4, cls.mail_group.id)],
        })

    def test_is_email_configuration(self):
        """Test email configuration parameter."""

        settings = self.env['res.config.settings'].create({
            'is_email': True,
        })

        settings.execute()

        value = self.env['ir.config_parameter'].sudo().get_str(
            'all_in_one_announcements.is_email'
        )

        self.assertEqual(value, 'True')

    def test_email_send_disabled(self):
        """Test email sending when configuration is disabled."""

        self.env['ir.config_parameter'].sudo().set_str(
            'all_in_one_announcements.is_email', False
        )

        with patch.object(
                type(self.env['mail.template']),
                'send_mail',
        ) as mock_send:
            self.settings.email_send()

            mock_send.assert_not_called()

    def test_email_send_enabled(self):
        """Test email sending when configuration is enabled."""

        self.env['ir.config_parameter'].sudo().set_str(
            'all_in_one_announcements.is_email', True
        )

        with patch.object(
            type(self.env['mail.template']),
            'send_mail',
        ) as mock_send:

            self.settings.email_send()

            mock_send.assert_called_once()
            self.assertEqual(
                mock_send.call_args.kwargs['email_values']['email_to'],
                ','.join(self.mail_group.user_ids.mapped('email')
                         or self.mail_group.user_ids.mapped('login')),
            )

    def test_email_send_without_manager_email(self):
        """Test email sending when manager group has no recipients."""

        self.env['ir.config_parameter'].sudo().set_str(
            'all_in_one_announcements.is_email', True
        )

        self.mail_group.user_ids = [(5, 0, 0)]

        with patch.object(
            type(self.env['mail.template']),
            'send_mail',
        ) as mock_send:

            self.settings.email_send()

            mock_send.assert_not_called()
