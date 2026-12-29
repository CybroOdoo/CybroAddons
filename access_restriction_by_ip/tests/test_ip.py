# -*- coding: utf-8 -*-
#############################################################################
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
#############################################################################
import json
from datetime import datetime, timedelta
import xmlrpc.client

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, tagged, new_test_user

OTHER, HERE = '10.9.9.9', '127.0.0.1'
DENIED = 'Not allowed to login from this IP'


@tagged('post_install', '-at_install')
class TestIp(HttpCase):
    def setUp(self):
        super().setUp()
        self.user = new_test_user(self.env, 'ipuser', password='ipuser_pass_123')

    def allow(self, ip):
        self.user.sudo().allowed_ip_ids.unlink()
        self.env['allowed.ips'].create({'user_ip_id': self.user.id, 'ip_address': ip})
        self.env.flush_all()

    def web_login(self, password='ipuser_pass_123'):
        self.authenticate(None, None)
        from odoo.http.requestlib import Request
        return self.url_open('/web/login', data={
            'login': 'ipuser', 'password': password,
            'csrf_token': Request.csrf_token(self)}, allow_redirects=False)

    def json_login(self):
        return self.url_open('/web/session/authenticate', data=json.dumps({'jsonrpc': '2.0', 'params': {
            'db': self.env.cr.dbname, 'login': 'ipuser', 'password': 'ipuser_pass_123'}}),
            headers={'Content-Type': 'application/json'}).json()

    def test_web_login(self):
        self.allow(OTHER)
        res = self.web_login()
        self.assertEqual(res.status_code, 200)
        self.assertIn(DENIED, res.text)
        res = self.web_login('wrong')
        self.assertNotIn(DENIED, res.text, "restriction disclosed without password")
        self.allow(HERE)
        self.assertEqual(self.web_login().status_code, 303)

    def test_json_login(self):
        self.allow(OTHER)
        self.assertIn(DENIED, json.dumps(self.json_login()))
        self.allow(HERE)
        self.assertEqual(self.json_login()['result']['uid'], self.user.id)

    def test_no_restriction(self):
        self.assertEqual(self.web_login().status_code, 303)

    def test_rpc(self):
        common, models = self.xmlrpc_common, self.xmlrpc_object
        args = (self.env.cr.dbname, self.user.id, 'ipuser_pass_123', 'res.partner', 'search_count', [[]])
        self.allow(HERE)
        models.execute_kw(*args)  # warms the password cache
        self.allow(OTHER)
        with self.assertRaises(xmlrpc.client.Fault):
            models.execute_kw(*args)
        self.assertFalse(common.authenticate(self.env.cr.dbname, 'ipuser', 'ipuser_pass_123', {}))
        def jsonrpc():
            return self.url_open('/jsonrpc', data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'service': 'object', 'method': 'execute_kw', 'args': list(args)}}),
                headers={'Content-Type': 'application/json'}).json()
        self.assertIn(DENIED, json.dumps(jsonrpc()))
        self.allow(HERE)
        self.assertIn('result', jsonrpc())
        self.assertEqual(common.authenticate(self.env.cr.dbname, 'ipuser', 'ipuser_pass_123', {}), self.user.id)

    def test_api_key_bearer(self):
        key = self.env['res.users.apikeys'].with_user(self.user)._generate('rpc', 'k', datetime.now() + timedelta(days=1))
        def call():
            return self.url_open('/json/2/res.partner/search_count', data='{"domain": []}',
                                 headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
        self.allow(HERE)
        self.assertEqual(call().status_code, 200)
        self.allow(OTHER)
        self.assertEqual(call().status_code, 403)

    def test_session_logged_out(self):
        self.authenticate('ipuser', 'ipuser_pass_123')
        def info():
            return self.url_open('/web/session/get_session_info', data='{}',
                                 headers={'Content-Type': 'application/json'}).json()
        self.assertEqual(info()['result']['uid'], self.user.id)
        self.allow(OTHER)
        self.assertIn('error', info())
        self.allow(HERE)
        self.assertIn('error', info(), "session must stay logged out")

    def test_rights_and_validation(self):
        self.allow(HERE)
        line = self.user.sudo().allowed_ip_ids
        with self.assertRaises(AccessError):
            line.with_user(self.user).unlink()
        with self.assertRaises(AccessError):
            self.env['allowed.ips'].with_user(self.user).create({'user_ip_id': self.user.id, 'ip_address': HERE})
        self.user.with_user(self.user).read(['name'])
        with self.assertRaises(ValidationError):
            self.allow('1.2.3.4.5.6.6')
