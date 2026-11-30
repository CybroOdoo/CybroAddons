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
import json

from odoo.tests.common import HttpCase, tagged

URL = '/webhook/google-form'


@tagged('post_install', '-at_install')
class TestSmartLeadCaptureController(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.icp = cls.env['ir.config_parameter'].sudo()
        cls.icp.set_param('smart_lead_capture.webhook_secret', 's3cret')

    def _post(self, payload, token='s3cret', url=URL, raw=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Webhook-Token'] = token
        body = raw if raw is not None else json.dumps(payload)
        return self.url_open(url, data=body, headers=headers)

    def test_rejects_when_secret_not_configured(self):
        self.icp.set_param('smart_lead_capture.webhook_secret', False)
        response = self._post({'email': 'a@test.com'})
        self.assertEqual(response.status_code, 403)

    def test_rejects_missing_or_wrong_token(self):
        self.assertEqual(
            self._post({'email': 'a@test.com'}, token=None).status_code, 403)
        self.assertEqual(
            self._post({'email': 'a@test.com'}, token='nope').status_code,
            403)
        self.assertFalse(self.env['crm.lead'].search(
            [('email_from', '=', 'a@test.com')]))

    def test_creates_then_updates_lead(self):
        response = self._post({
            'full_name': 'Web Lead', 'email': 'web@test.com',
            'budget': '1000'})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['action'], 'created')
        lead = self.env['crm.lead'].browse(data['lead_id'])
        self.assertEqual(lead.lead_source_channel, 'google_form')

        response = self._post({'email': 'web@test.com', 'message': 'again'})
        self.assertEqual(response.json()['action'], 'updated')
        logs = self.env['slc.webhook.log'].search([], limit=2)
        self.assertEqual(logs.mapped('action'), ['updated', 'created'])
        self.assertEqual(logs[1].lead_id, lead)

    def test_token_in_query_string(self):
        response = self._post(
            {'full_name': 'Query Token'}, token=None,
            url=URL + '?token=s3cret')
        self.assertEqual(response.status_code, 200)

    def test_bad_requests(self):
        self.assertEqual(self._post(None, raw=' ').status_code, 400)
        self.assertEqual(self._post(None, raw='{not json').status_code, 400)
        self.assertEqual(self._post(None, raw='[1, 2]').status_code, 400)
        self.assertEqual(self._post({'company': 'X'}).status_code, 400)
        errors = self.env['slc.webhook.log'].search_count(
            [('status', '=', 'error')])
        self.assertEqual(errors, 4)

    def test_get_not_allowed(self):
        response = self.url_open(URL)
        self.assertEqual(response.status_code, 405)
