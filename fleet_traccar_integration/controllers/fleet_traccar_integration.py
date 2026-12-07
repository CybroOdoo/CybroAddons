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

from hmac import compare_digest

from odoo import fields, http
from odoo.http import request


class TraccarWebhook(http.Controller):

    def _receive(self, resource, handler):
        config = request.env['fleet.traccar.config'].sudo().search([], limit=1)
        secret = config.webhook_secret
        token = request.httprequest.headers.get('X-Webhook-Token', '')
        if not secret or not compare_digest(secret.encode(), token.encode()):
            return request.make_json_response({'status': 'error', 'message': 'Forbidden'}, status=403)

        try:
            body = request.get_json_data()
        except ValueError:
            body = None
        legacy = isinstance(body, dict) and 'params' in body
        envelope = body.get('params') if legacy else body
        payload = envelope.get(resource, envelope) if isinstance(envelope, dict) else None
        device_id = payload.get('deviceId') if isinstance(payload, dict) else None
        if type(device_id) is not int or device_id <= 0:
            return request.make_json_response(
                {'status': 'error', 'message': 'A positive integer deviceId is required'}, status=400,
            )

        device = request.env['fleet.traccar.device'].sudo().search(
            [('traccar_id', '=', device_id)], limit=1,
        )
        if not device:
            return request.make_json_response({'status': 'error', 'message': 'Unknown device'}, status=404)
        vehicle = device.vehicle_id or request.env['fleet.vehicle'].sudo().search(
            [('traccar_device_id', '=', device.id)], limit=1,
        )
        error = handler(payload, device, vehicle)
        if error:
            return error

        result = {'status': 'success'}
        if legacy:
            result = {'jsonrpc': '2.0', 'id': body.get('id'), 'result': result}
        return request.make_json_response(result)

    @http.route('/traccar/webhook/position', type='http', auth='public', csrf=False, methods=['POST'])
    def traccar_position(self):
        """Receive a position forwarded by Traccar."""
        return self._receive('position', self._store_position)

    def _store_position(self, payload, device, vehicle):
        if not vehicle:
            return request.make_json_response({'status': 'error', 'message': 'No linked vehicle'}, status=404)
        for key, limit in (('latitude', 90), ('longitude', 180)):
            value = payload.get(key)
            if type(value) not in (float, int) or not -limit <= value <= limit:
                return request.make_json_response(
                    {'status': 'error', 'message': f'Invalid {key}'}, status=400,
                )
        vehicle._process_position(payload)

    @http.route('/traccar/webhook/event', type='http', auth='public', csrf=False, methods=['POST'])
    def traccar_event(self):
        """Receive an event forwarded by Traccar."""
        return self._receive('event', self._store_event)

    def _store_event(self, payload, device, vehicle):
        events = request.env['fleet.traccar.event'].sudo()
        event_id = payload.get('id', 0)
        if event_id:
            device.lock_for_update()
            if events.search_count([('device_id', '=', device.id), ('traccar_event_id', '=', event_id)]):
                return
        event_type = payload.get('type')
        event_types = dict(events.fields_get(['event_type'])['event_type']['selection'])
        event_time = request.env['fleet.vehicle']._parse_traccar_datetime(
            payload.get('eventTime') or payload.get('serverTime')
        )
        events.create({
            'vehicle_id': vehicle.id,
            'device_id': device.id,
            'event_type': event_type if event_type in event_types else 'other',
            'event_time': event_time or fields.Datetime.now(),
            'traccar_event_id': event_id,
            'geofence_id': payload.get('geofenceId', 0),
            'attributes': payload.get('attributes'),
        })
