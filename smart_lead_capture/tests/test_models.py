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
from unittest.mock import MagicMock, patch

import requests

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged

REQUESTS_POST = 'odoo.addons.smart_lead_capture.models.crm_lead.requests.post'


@tagged('post_install', '-at_install')
class TestSmartLeadCapture(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref('base.user_admin')
        cls.icp = cls.env['ir.config_parameter'].sudo()
        cls.Lead = cls.env['crm.lead']

    def _set_twilio(self):
        for key, value in (
                ('twilio_account_sid', 'AC123'),
                ('twilio_auth_token', 'token'),
                ('twilio_whatsapp_from', 'whatsapp:+1111'),
                ('whatsapp_notify_number', 'whatsapp:+2222')):
            self.icp.set_param('smart_lead_capture.' + key, value)

    # -- settings --------------------------------------------------------
    def test_settings_values(self):
        self.env['res.config.settings'].create({
            'slc_default_salesperson_id': self.admin.id,
            'slc_webhook_secret': 'secret',
            'slc_twilio_account_sid': 'SID123',
            'slc_twilio_auth_token': 'TOKEN123',
            'slc_twilio_whatsapp_from': 'whatsapp:+1111',
            'slc_whatsapp_notify_number': 'whatsapp:+2222',
            'slc_outbound_webhook_url': 'https://example.com/hook',
        }).execute()
        get = self.icp.get_param
        self.assertEqual(
            get('smart_lead_capture.default_salesperson_id'),
            str(self.admin.id))
        self.assertEqual(get('smart_lead_capture.webhook_secret'), 'secret')
        self.assertEqual(
            get('smart_lead_capture.twilio_account_sid'), 'SID123')
        self.assertEqual(
            get('smart_lead_capture.outbound_webhook_url'),
            'https://example.com/hook')

    # -- source channel / outbound webhook ---------------------------------
    def test_default_source_channel(self):
        lead = self.Lead.create({'name': 'Manual lead'})
        self.assertEqual(lead.lead_source_channel, 'manual')

    def test_outbound_webhook_on_create_and_write(self):
        self.icp.set_param(
            'smart_lead_capture.outbound_webhook_url', 'https://x.test/hook')
        with patch(REQUESTS_POST) as post:
            post.return_value = MagicMock(status_code=200)
            lead = self.Lead.create({'name': 'Hooked'})
            self.assertEqual(post.call_count, 1)
            self.assertEqual(
                post.call_args.kwargs['json']['event'], 'lead.created')
            lead.write({'phone': '123'})
            self.assertEqual(post.call_count, 2)
            self.assertEqual(
                post.call_args.kwargs['json']['event'], 'lead.updated')
            self.assertEqual(post.call_args.args[0], 'https://x.test/hook')

    def test_outbound_webhook_skipped_when_unset_or_invalid(self):
        with patch(REQUESTS_POST) as post:
            self.Lead.create({'name': 'No URL'})
            self.icp.set_param(
                'smart_lead_capture.outbound_webhook_url', 'ftp://bad')
            self.Lead.create({'name': 'Bad URL'})
            post.assert_not_called()

    def test_outbound_webhook_failure_is_logged_not_raised(self):
        self.icp.set_param(
            'smart_lead_capture.outbound_webhook_url', 'https://x.test/hook')
        with patch(REQUESTS_POST,
                   side_effect=requests.ConnectionError('down')), \
                self.assertLogs(
                    'odoo.addons.smart_lead_capture.models.crm_lead',
                    level='ERROR'):
            lead = self.Lead.create({'name': 'Resilient'})
        self.assertTrue(lead.exists())

    # -- email -------------------------------------------------------------
    def test_email_sent_to_salesperson(self):
        lead = self.Lead.create({
            'name': 'Mail lead', 'contact_name': 'Jane Doe',
            'user_id': self.admin.id, 'expected_revenue': 1500,
        })
        before = self.env['mail.message'].search([], order='id desc',
                                                 limit=1).id
        lead.send_lead_email_notification()
        message = self.env['mail.message'].search(
            [('id', '>', before), ('res_id', '=', lead.id),
             ('model', '=', 'crm.lead')], limit=1)
        self.assertTrue(message)
        self.assertIn('Mail lead', message.subject)
        self.assertIn('Jane Doe', message.body)
        self.assertEqual(message.partner_ids, self.admin.partner_id)

    def test_email_skipped_without_salesperson(self):
        lead = self.Lead.create({'name': 'Nobody', 'user_id': False})
        before = self.env['mail.message'].search_count(
            [('subject', 'ilike', 'New Lead Assigned')])
        lead.send_lead_email_notification()
        after = self.env['mail.message'].search_count(
            [('subject', 'ilike', 'New Lead Assigned')])
        self.assertEqual(before, after)

    # -- WhatsApp ----------------------------------------------------------
    def test_whatsapp_sent_through_twilio(self):
        self._set_twilio()
        lead = self.Lead.create({
            'name': 'WA', 'contact_name': 'Ann', 'user_id': self.admin.id})
        with patch(REQUESTS_POST) as post:
            post.return_value = MagicMock()
            lead.send_whatsapp_notification()
        self.assertEqual(post.call_count, 1)
        self.assertIn('AC123', post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs['auth'], ('AC123', 'token'))
        self.assertIn('Ann', post.call_args.kwargs['data']['Body'])

    def test_whatsapp_skipped_when_not_configured(self):
        lead = self.Lead.create({'name': 'WA off'})
        with patch(REQUESTS_POST) as post:
            lead.send_whatsapp_notification()
            post.assert_not_called()

    def test_whatsapp_failure_is_logged_not_raised(self):
        self._set_twilio()
        lead = self.Lead.create({'name': 'WA fail'})
        with patch(REQUESTS_POST,
                   side_effect=requests.Timeout('slow')), \
                self.assertLogs(
                    'odoo.addons.smart_lead_capture.models.crm_lead',
                    level='ERROR'):
            lead.send_whatsapp_notification()

    # -- inbound processing ------------------------------------------------
    def test_process_creates_lead(self):
        self.icp.set_param(
            'smart_lead_capture.default_salesperson_id', self.admin.id)
        partner = self.env['res.partner'].create({
            'name': 'Known', 'email': 'known@test.com'})
        result = self.Lead.slc_process_webhook({
            'full_name': 'Known Person', 'email': 'known@test.com',
            'phone': '555-1000', 'company': 'ACME',
            'product_interest': 'ERP', 'budget': '$1,500.50',
            'message': 'Hello', 'city': 'Kochi',
        })
        self.assertEqual(result['action'], 'created')
        lead = self.Lead.browse(result['lead_id'])
        self.assertEqual(lead.name, 'Known Person - ERP')
        self.assertEqual(lead.type, 'opportunity')
        self.assertEqual(lead.lead_source_channel, 'google_form')
        self.assertEqual(lead.user_id, self.admin)
        self.assertEqual(lead.partner_id, partner)
        self.assertEqual(lead.expected_revenue, 1500.50)
        self.assertEqual(lead.partner_name, 'ACME')
        self.assertIn('Kochi', lead.description)
        self.assertEqual(result['assigned_to'], self.admin.name)

    def test_process_without_name_and_invalid_budget(self):
        result = self.Lead.slc_process_webhook(
            {'email': 'x@test.com', 'budget': 'lots'})
        lead = self.Lead.browse(result['lead_id'])
        self.assertEqual(lead.name, 'New Lead from Google Form')
        self.assertEqual(lead.expected_revenue, 0)

    def test_process_escapes_html(self):
        result = self.Lead.slc_process_webhook({
            'full_name': 'Evil', 'message': '<script>alert(1)</script>'})
        lead = self.Lead.browse(result['lead_id'])
        self.assertNotIn('<script>', lead.description)
        self.assertIn('&lt;script&gt;', lead.description)

    def test_process_requires_identity(self):
        with self.assertRaises(ValidationError):
            self.Lead.slc_process_webhook({'company': 'Nameless Inc'})

    def test_duplicate_by_email_updates_lead(self):
        first = self.Lead.slc_process_webhook(
            {'full_name': 'Dup', 'email': 'dup@test.com'})
        result = self.Lead.slc_process_webhook({
            'email': 'dup@test.com', 'phone': '999', 'company': 'New Co',
            'message': 'Second message', 'budget': '2000'})
        self.assertEqual(result['action'], 'updated')
        self.assertEqual(result['matched_by'], 'email')
        self.assertEqual(result['lead_id'], first['lead_id'])
        lead = self.Lead.browse(first['lead_id'])
        self.assertEqual(lead.phone, '999')
        self.assertEqual(lead.partner_name, 'New Co')
        self.assertEqual(lead.expected_revenue, 2000)
        self.assertIn('Second message', lead.description)
        self.assertIn('Dup', lead.description)

    def test_duplicate_by_phone_and_mobile(self):
        by_phone = self.Lead.create({'name': 'P', 'phone': '5551234567'})
        result = self.Lead.slc_process_webhook({'phone': '555 123-4567'})
        self.assertEqual(result['matched_by'], 'phone')
        self.assertEqual(result['lead_id'], by_phone.id)
        by_mobile = self.Lead.create({'name': 'M', 'mobile': '7770001111'})
        result = self.Lead.slc_process_webhook({'phone': '777 000-1111'})
        self.assertEqual(result['matched_by'], 'mobile')
        self.assertEqual(result['lead_id'], by_mobile.id)

    def test_default_salesperson_helper(self):
        self.assertFalse(self.Lead._slc_get_default_salesperson())
        self.icp.set_param('smart_lead_capture.default_salesperson_id', '0')
        self.assertFalse(self.Lead._slc_get_default_salesperson())
        self.icp.set_param(
            'smart_lead_capture.default_salesperson_id', 'abc')
        self.assertFalse(self.Lead._slc_get_default_salesperson())

    # -- log model access --------------------------------------------------
    def test_log_access_rights(self):
        log = self.env['slc.webhook.log'].create({
            'name': 'Test', 'status': 'success'})
        manager = new_test_user(
            self.env, login='slc_manager',
            groups='sales_team.group_sale_manager')
        salesman = new_test_user(
            self.env, login='slc_salesman',
            groups='sales_team.group_sale_salesman')
        self.assertEqual(
            self.env['slc.webhook.log'].with_user(manager).search(
                [('id', '=', log.id)]), log)
        log.with_user(manager).write({'message': 'Updated'})
        self.assertEqual(log.message, 'Updated')
        with self.assertRaises(AccessError):
            self.env['slc.webhook.log'].with_user(salesman).search([])
