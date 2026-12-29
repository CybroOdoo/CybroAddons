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
from unittest.mock import patch

from odoo.addons.bus.tests.common import WebsocketCase
from odoo.tests import tagged, new_test_user
from odoo.tools import config

DENIED = 'Not allowed to login from this IP'
PHONE, OFFICE = '49.37.1.20', '103.139.64.225'
UA = {'User-Agent': 'Mozilla/5.0 (Linux; Android 14) OdooMobile (Android)'}


@tagged('post_install', '-at_install')
class TestMobile(WebsocketCase):
    def setUp(self):
        super().setUp()
        self.user = new_test_user(self.env, 'mob', password='mob_pass_123456')
        self.env['allowed.ips'].create({'user_ip_id': self.user.id, 'ip_address': OFFICE})
        self.env.flush_all()

    def proxied(self, ip):
        return dict(UA, **{'X-Forwarded-For': ip, 'X-Forwarded-Host': '127.0.0.1'})

    def rpc(self, url, params, ip):
        return self.url_open(url, data=json.dumps({'jsonrpc': '2.0', 'params': params}),
                             headers=dict(self.proxied(ip), **{'Content-Type': 'application/json'})).json()

    def test_app_login_and_session_behind_proxy(self):
        creds = {'db': self.env.cr.dbname, 'login': 'mob', 'password': 'mob_pass_123456'}
        with patch.dict(config.options, {'proxy_mode': True}):
            self.assertIn(DENIED, json.dumps(self.rpc('/web/session/authenticate', creds, PHONE)))
            self.assertEqual(self.rpc('/web/session/authenticate', creds, OFFICE)['result']['uid'], self.user.id)
            self.assertEqual(self.rpc('/web/session/get_session_info', {}, OFFICE)['result']['uid'], self.user.id)
            # phone leaves the office network
            self.assertIn('error', self.rpc('/web/session/get_session_info', {}, PHONE))
            self.assertIn('error', self.rpc('/web/session/get_session_info', {}, OFFICE))

    def test_url_without_route_logs_out(self):
        session = self.authenticate('mob', 'mob_pass_123456')
        from odoo.http.session import session_store
        res = self.url_open('/no-such-page', headers=UA)
        self.assertEqual(res.status_code, 404)
        self.assertFalse(session_store().get(session.sid).uid)

    def allow(self, ip):
        self.user.sudo().allowed_ip_ids.ip_address = ip
        self.env.flush_all()

    def test_websocket(self):
        self.allow('127.0.0.1')
        session = self.authenticate('mob', 'mob_pass_123456')
        ws = self.websocket_connect(cookie=f'session_id={session.sid}')
        self.subscribe(ws, [], 0)
        self.allow(OFFICE)
        ws.send(json.dumps({'event_name': 'subscribe', 'data': {'channels': [], 'last': 0}}))
        import logging, struct
        log = logging.getLogger(__name__)
        for _ in range(10):
            opcode, payload = ws.recv_data(control_frame=True)
            log.info('FRAME %s %s', opcode, payload[:300])
            if opcode == 8:
                break
        self.assertEqual((opcode, struct.unpack('!H', payload[:2])[0]), (8, 4001))
