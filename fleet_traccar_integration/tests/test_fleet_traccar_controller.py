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

from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestFleetTraccarController(HttpCase):

    def setUp(self):
        super().setUp()
        self.config = self.env['fleet.traccar.config'].create({
            'traccar_url': 'https://traccar.example.com',
            'traccar_username': 'user',
            'traccar_password': 'password',
            'webhook_secret': 'test-token',
        })
        self.brand = self.env['fleet.vehicle.model.brand'].create({'name': 'Test Brand'})
        self.model = self.env['fleet.vehicle.model'].create({
            'name': 'Test Model',
            'brand_id': self.brand.id,
        })
        self.device = self.env['fleet.traccar.device'].create({
            'name': 'Test Device',
            'traccar_id': 123,
            'unique_id': 'unique-123',
        })
        self.vehicle = self.env['fleet.vehicle'].create({
            'model_id': self.model.id,
            'name': 'Test Vehicle',
            'traccar_device_id': self.device.id,
        })

    def _post_webhook(self, resource, payload, token='test-token'):
        headers = {'Content-Type': 'application/json'}
        if token is not None:
            headers['X-Webhook-Token'] = token
        return self.url_open(
            f'/traccar/webhook/{resource}',
            data=json.dumps(payload),
            headers=headers,
        )

    def test_traccar_position_webhook(self):
        response = self._post_webhook('position', {
            'device': {'id': 123},
            'position': {
                'id': 456,
                'deviceId': 123,
                'latitude': 45.0,
                'longitude': 5.0,
                'speed': 10.0,
                'fixTime': '2026-06-06T12:00:00Z',
                'attributes': {'batteryLevel': 80},
            },
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {'status': 'success'})
        self.vehicle.invalidate_recordset(['last_latitude', 'last_battery', 'position_count'])
        self.assertEqual(self.vehicle.last_latitude, 45.0)
        self.assertEqual(self.vehicle.last_battery, 80.0)
        self.assertEqual(self.vehicle.position_count, 1)

    def test_traccar_event_webhook(self):
        payload = {
            'device': {'id': 123},
            'event': {
                'deviceId': 123,
                'type': 'deviceOverspeed',
                'eventTime': '2026-06-06T12:30:00Z',
                'id': 999,
                'attributes': {'speed': 120},
            },
        }
        for _attempt in range(2):
            response = self._post_webhook('event', payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {'status': 'success'})
        events = self.env['fleet.traccar.event'].search([('device_id', '=', self.device.id)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events.event_type, 'deviceOverspeed')
        self.assertEqual(events.vehicle_id, self.vehicle)

    def test_webhooks_reject_unauthorized_requests(self):
        for token in (None, 'incorrect'):
            for resource in ('event', 'position'):
                with self.subTest(resource=resource, token=token):
                    response = self._post_webhook(resource, {
                        resource: {'deviceId': 123, 'id': 999, 'latitude': 45.0, 'longitude': 5.0},
                    }, token=token)
                    self.assertEqual(response.status_code, 403, response.text)
        self.config.webhook_secret = False
        self.assertEqual(self._post_webhook('event', {'event': {'deviceId': 123}}).status_code, 403)
        self.assertFalse(self.env['fleet.traccar.event'].search([('device_id', '=', self.device.id)]))
        self.assertFalse(self.env['fleet.traccar.position'].search([('device_id', '=', self.device.id)]))

    def test_legacy_webhook_with_token(self):
        response = self._post_webhook('event', {
            'jsonrpc': '2.0', 'id': 42, 'params': {'deviceId': 123, 'type': 'ignitionOn'},
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {'jsonrpc': '2.0', 'id': 42, 'result': {'status': 'success'}})
