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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
import xmlrpc.client
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.exceptions import AccessDenied, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import new_test_user
from odoo.tools import mute_logger

from odoo.addons.user_access_studio.models import res_users


@tagged('post_install', '-at_install')
class TestLoginRules(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, login='access_studio_http', password='access_studio_http',
            groups='base.group_user,base.group_partner_manager,base.group_allow_export')
        cls.partner = cls.env['res.partner'].create({'name': 'Target', 'ref': 'SECRET'})

    def profile(self, **vals):
        return self.env['access.studio.profile'].create({
            'name': 'Restricted', 'user_ids': [Command.set(self.user.ids)], **vals})

    def login(self):
        self.authenticate(None, None)
        page = self.url_open('/web/login')
        token = page.text.split('csrf_token: "')[1].split('"')[0]
        return self.url_open('/web/login', data={
            'login': 'access_studio_http', 'password': 'access_studio_http', 'csrf_token': token})

    def call(self, model, method, *args, **kwargs):
        response = self.url_open(
            f'/web/dataset/call_kw/{model}/{method}', headers={'Content-Type': 'application/json'},
            data=json.dumps({'params': {'model': model, 'method': method, 'args': args, 'kwargs': kwargs}}))
        return response.json()

    def connected(self):
        return 'result' in self.call('res.users', 'context_get')

    @mute_logger('odoo.addons.rpc.controllers.xmlrpc')  # deprecated, still open to clients
    def xmlrpc(self, method, *args):
        return self.xmlrpc_object.execute_kw(
            self.env.cr.dbname, self.user.id, 'access_studio_http', 'res.partner', method, list(args))

    @mute_logger('odoo.http', 'odoo.addons.base.models.res_users')
    def test_block_login(self):
        self.assertIn('/odoo', self.login().url)
        self.assertTrue(self.connected())
        profile = self.profile(block_login=True)
        self.assertFalse(self.connected(), "the open session is closed")
        self.assertIn('Your login is blocked', self.login().text)
        with self.assertRaises(xmlrpc.client.Fault):
            self.xmlrpc('search_count', [])
        profile.active = False
        self.assertIn('/odoo', self.login().url)
        self.assertTrue(self.xmlrpc('search_count', []))

    @mute_logger('odoo.http', 'odoo.addons.base.models.res_users')
    def test_allowed_ips(self):
        profile = self.profile(allowed_ips='203.0.113.7, 198.51.100.0/24')
        self.assertIn('from this network', self.login().text)
        with self.assertRaises(xmlrpc.client.Fault):
            self.xmlrpc('search_count', [])
        with self.assertRaises(AccessDenied):
            # no request at all: the address is unknown
            self.env['res.users']._check_uid_passwd(self.user.id, 'access_studio_http')
        profile.allowed_ips = '203.0.113.7 127.0.0.0/8'
        self.assertTrue(self.xmlrpc('search_count', []))
        self.assertIn('/odoo', self.login().url)
        self.assertTrue(self.connected())
        with self.assertRaises(ValidationError):
            profile.allowed_ips = '300.1.1.1'

    @mute_logger('odoo.http')
    def test_api_key(self):
        key = self.env['res.users.apikeys'].with_user(self.user)._generate(
            'rpc', 'probe', datetime.now() + timedelta(days=1))
        self.env.flush_all()

        def search():
            self.authenticate(None, None)
            return self.url_open('/json/2/res.partner/search_count', headers={
                'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                data=json.dumps({'domain': []})).status_code

        self.assertEqual(search(), 200)
        self.profile(block_login=True)
        self.assertNotEqual(search(), 200)

    @mute_logger('odoo.http')
    def test_single_session(self):
        self.profile(single_session=True)
        self.login()
        self.assertTrue(self.connected())
        first = self.opener.cookies.copy()
        self.login()
        self.assertTrue(self.connected())
        second = self.opener.cookies.copy()
        self.assertNotEqual(first['session_id'], second['session_id'])
        self.opener.cookies = first
        self.assertFalse(self.connected(), "the older session is closed")
        self.opener.cookies = second
        self.assertTrue(self.connected())

    @mute_logger('odoo.http')
    def test_idle(self):
        self.profile(idle_minutes=10)
        self.login()
        self.assertTrue(self.connected())
        real_time = res_users.time.time
        for minutes, expected in ((9, True), (18, True), (29, False)):
            with patch.object(res_users, 'time') as clock:
                clock.time.side_effect = lambda: real_time() + minutes * 60
                self.assertEqual(self.connected(), expected, f"after {minutes} minutes")

    @mute_logger('odoo.http')
    def test_closed_session_gets_the_login_page(self):
        """A refused session is really logged out: no endless redirection."""
        profile = self.profile()
        for vals in (
            {'block_login': True},
            {'allowed_ips': '10.20.0.0/16'},
            {'single_session': True},
            {'idle_minutes': 10},
        ):
            for path in ('/odoo', '/web/login?redirect=/odoo', '/web/webclient/load_menus'):
                with self.subTest(rule=vals, path=path):
                    profile.write({
                        'block_login': False, 'allowed_ips': False, 'single_session': False, 'idle_minutes': 0})
                    self.login()
                    self.assertTrue(self.connected())
                    profile.write(vals)
                    minutes = 0
                    if vals.get('single_session'):
                        self.user.access_studio_session = 'another session'
                    if vals.get('idle_minutes'):
                        self.assertTrue(self.connected())
                        minutes = 11
                    real_time = res_users.time.time
                    with patch.object(res_users, 'time') as clock:
                        clock.time.side_effect = lambda: real_time() + minutes * 60
                        page = self.url_open(path)
                    self.assertEqual(page.status_code, 200)
                    self.assertIn('/web/login', page.url)
                    self.assertIn('name="password"', page.text)

    def test_debug(self):
        self.login()
        self.assertIn('debug: "1"', self.url_open('/odoo?debug=1').text)
        self.profile(disable_debug=True)
        self.assertNotIn('debug: "1"', self.url_open('/odoo?debug=1').text)

    def test_administrators_are_not_locked_out(self):
        admin = self.env.ref('base.user_admin')
        managers = self.env.ref('user_access_studio.group_access_studio_manager').all_user_ids
        with self.assertRaises(ValidationError):
            self.profile(block_login=True, user_ids=[Command.set(managers.ids)])
        with self.assertRaises(ValidationError):
            self.env['access.studio.profile'].with_user(admin).create({
                'name': 'Self', 'block_login': True, 'user_ids': [Command.set(admin.ids)]})
        # a profile on everyone spares them
        self.profile(block_login=True, user_ids=[], group_ids=[Command.set(self.env.ref('base.group_user').ids)])
        self.assertFalse(admin._access_studio_refusal())
        self.assertTrue(self.user._access_studio_refusal())

    @mute_logger('odoo.http')
    def test_real_requests(self):
        """The rules hold for a browser and for XML-RPC, sub-records included."""
        model_id = self.env['ir.model']._get_id('res.partner')
        self.profile(
            model_rule_ids=[Command.create({
                'model_id': model_id, 'no_create': True, 'no_unlink': True, 'no_export': True})],
            field_rule_ids=[Command.create({
                'model_id': model_id, 'field_id': self.env['ir.model.fields']._get('res.partner', 'ref').id})])
        self.login()
        for method, args in {
            'create': [{'name': 'New'}],
            'web_save': [[], {'name': 'New'}, {}],
            'unlink': [[self.partner.id]],
            'export_data': [[self.partner.id], ['name']],
            'write': [[self.partner.id], {'child_ids': [[0, 0, {'name': 'Child'}]]}],
            'search': [[['ref', '=', 'SECRET']]],
        }.items():
            with self.subTest(method=method):
                answer = self.call('res.partner', method, *args)
                self.assertEqual(answer.get('error', {}).get('data', {}).get('name'),
                                 'odoo.exceptions.AccessError', answer)
                if method != 'web_save':
                    with self.assertRaises(xmlrpc.client.Fault):
                        self.xmlrpc(method, *args)
        self.assertNotIn('SECRET', str(self.xmlrpc('read', [self.partner.id])))
        self.assertTrue(self.call('res.partner', 'write', [self.partner.id], {'name': 'Allowed'})['result'])

    @mute_logger('odoo.http', 'odoo.addons.base.models.res_users')
    def test_attempts_are_logged(self):
        Log = self.env['access.studio.log']
        Log.search([]).unlink()
        self.profile(model_rule_ids=[Command.create({
            'model_id': self.env['ir.model']._get_id('res.partner'), 'no_unlink': True})])
        self.login()
        self.call('res.partner', 'unlink', [self.partner.id])
        log = Log.search([])
        self.assertEqual(len(log), 1)
        self.assertEqual((log.user_id, log.profile_name, log.operation, log.model_name, log.record_ids),
                         (self.user, 'Restricted', 'unlink', 'res.partner', str(self.partner.id)))
        self.assertEqual(log.ip_address, '127.0.0.1')
        self.profile(name='Blocked', block_login=True)
        self.login()
        self.assertEqual(Log.search([], limit=1).operation, 'login')

    def test_export_route(self):
        profile = self.profile()
        self.login()
        with mute_logger('odoo.http'):
            self.assertEqual(self.url_open(f'/user_access_studio/export?ids={profile.id}').status_code, 403)
        self.authenticate('admin', 'admin')
        response = self.url_open(f'/user_access_studio/export?ids={profile.id}')
        self.assertEqual(response.json()['profiles'][0]['name'], 'Restricted')

    def test_old_log_is_deleted(self):
        Log = self.env['access.studio.log']
        old = Log.create({'description': 'Old', 'date': fields.Datetime.now() - timedelta(days=91)})
        recent = Log.create({'description': 'Recent'})
        Log._gc_logs()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
