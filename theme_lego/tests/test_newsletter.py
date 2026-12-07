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

from odoo.tests import tagged

from .common import LegoHttpCase


@tagged('post_install', '-at_install')
class TestNewsletterSubscription(LegoHttpCase):
    """ /newsletter_subscription is used by the footer subscribe button. """

    def test_subscribe_then_duplicate(self):
        mailing_list = self.env.ref('mass_mailing.mailing_list_data')
        email = 'lego.subscriber@example.com'

        self.assertTrue(self._rpc('/newsletter_subscription', {'email': email}))
        contact = self.env['mailing.contact'].search([('email', '=', email)])
        self.assertEqual(len(contact), 1)
        self.assertIn(mailing_list, contact.list_ids)

        # subscribing again returns False and does not create a second contact
        self.assertFalse(self._rpc('/newsletter_subscription', {'email': email}))
        self.assertEqual(self.env['mailing.contact'].search_count([('email', '=', email)]), 1)

    def test_different_emails_create_different_contacts(self):
        for email in ('lego.a@example.com', 'lego.b@example.com'):
            self.assertTrue(self._rpc('/newsletter_subscription', {'email': email}))
        self.assertEqual(self.env['mailing.contact'].search_count(
            [('email', 'in', ['lego.a@example.com', 'lego.b@example.com'])]), 2)

    def test_empty_email_is_rejected(self):
        # covers `if not email: return False`
        before = self.env['mailing.contact'].search_count([])
        self.assertFalse(self._rpc('/newsletter_subscription', {'email': ''}))
        self.assertFalse(self._rpc('/newsletter_subscription', {'email': '   '}))
        self.assertFalse(self._rpc('/newsletter_subscription', {}))
        self.assertEqual(self.env['mailing.contact'].search_count([]), before)

    def test_logged_in_user_uses_partner_name(self):
        # covers the `else: name = request.env.user.partner_id.name` branch
        self.authenticate('admin', 'admin')
        email = 'lego.logged.in@example.com'
        self.assertTrue(self._rpc('/newsletter_subscription', {'email': email}))
        contact = self.env['mailing.contact'].search([('email', '=', email)])
        self.assertEqual(len(contact), 1)
        self.assertEqual(contact.name, self.env.ref('base.user_admin').partner_id.name)