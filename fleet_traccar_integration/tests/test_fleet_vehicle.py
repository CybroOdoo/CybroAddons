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
from datetime import timedelta
from unittest.mock import MagicMock, patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFleetVehicle(TransactionCase):

    def setUp(self):
        super().setUp()
        self.Config = self.env['fleet.traccar.config']
        self.Vehicle = self.env['fleet.vehicle']
        self.Device = self.env['fleet.traccar.device']

        # Setup config
        self.config = self.Config.create({
            'traccar_url': 'http://test.traccar.com',
            'traccar_username': 'user',
            'traccar_password': 'pass',
        })

        # Setup vehicle
        self.brand = self.env['fleet.vehicle.model.brand'].create({'name': 'Test Brand'})
        self.model = self.env['fleet.vehicle.model'].create({
            'name': 'Test Model',
            'brand_id': self.brand.id,
        })
        self.vehicle = self.Vehicle.create({
            'model_id': self.model.id,
            'name': 'Test Vehicle',
            'activate_traccar': True,
            'traccar_unique_id': 'unique-123',
        })

    def test_compute_counts(self):
        """Test the computation of related record counts."""
        for model, counter, values in (
            ('fleet.traccar.trip', 'trip_count', {}),
            ('fleet.traccar.event', 'event_count', {'event_time': fields.Datetime.now()}),
            ('fleet.traccar.position', 'position_count', {}),
        ):
            with self.subTest(counter=counter):
                self.assertEqual(self.vehicle[counter], 0)
                record = self.env[model].create({'vehicle_id': self.vehicle.id, **values})
                self.assertEqual(self.vehicle[counter], 1)
                record.unlink()
                self.assertEqual(self.vehicle[counter], 0)

    @patch('requests.get')
    def test_resolve_traccar_device_id(self, mock_get):
        """Test auto-linking of Traccar devices."""
        mock_response = MagicMock()
        mock_response.json.return_value = [{'id': 99, 'name': 'Dev 99', 'uniqueId': 'unique-123'}]
        mock_get.return_value = mock_response

        dev_id = self.vehicle._resolve_traccar_device_id(self.config)
        self.assertEqual(dev_id, 99)
        self.assertTrue(self.vehicle.traccar_device_id)
        self.assertEqual(self.vehicle.traccar_device_id.traccar_id, 99)

    @patch('requests.get')
    def test_action_refresh_location(self, mock_get):
        """Test fetching the latest location for a vehicle."""
        # Setup device
        device = self.Device.create({'name': 'Dev', 'traccar_id': 99, 'unique_id': 'unique-123'})
        self.vehicle.traccar_device_id = device

        mock_response = MagicMock()
        mock_response.json.return_value = [{
            'id': 1000,
            'latitude': 45.0,
            'longitude': 5.0,
            'speed': 10.0,
            'deviceTime': '2026-03-11T08:47:41Z',
            'attributes': {'batteryLevel': 80}
        }]
        mock_get.return_value = mock_response

        self.vehicle.action_refresh_location()
        self.assertEqual(self.vehicle.last_latitude, 45.0)
        self.assertEqual(self.vehicle.last_speed, 18.5) # 10 knots * 1.852

    @patch('requests.get')
    def test_action_fetch_trips(self, mock_get):
        """Test importing trip reports from Traccar."""
        device = self.Device.create({'name': 'Dev', 'traccar_id': 99, 'unique_id': 'unique-123'})
        self.vehicle.traccar_device_id = device

        mock_response = MagicMock()
        mock_response.json.return_value = [{
            'startTime': '2026-06-01T08:00:00Z',
            'endTime': '2026-06-01T09:00:00Z',
            'distance': 10000,
            'averageSpeed': 10,
            'maxSpeed': 20,
            'startLat': 45.0,
            'startLon': 5.0,
            'endLat': 45.1,
            'endLon': 5.1,
        }]
        mock_get.return_value = mock_response

        self.vehicle.action_fetch_trips()
        trip = self.env['fleet.traccar.trip'].search([('vehicle_id', '=', self.vehicle.id)])
        self.assertTrue(trip)
        self.assertEqual(trip.distance, 10.0)

    def test_process_position(self):
        """Test internal position processing logic."""
        pos_data = {
            'id': 500,
            'latitude': 10.0,
            'longitude': 20.0,
            'speed': 5.0,
            'deviceTime': '2026-06-06T12:00:00Z',
            'attributes': {'batteryLevel': 90, 'motion': True}
        }
        self.vehicle._process_position(pos_data)
        self.assertEqual(self.vehicle.last_latitude, 10.0)
        self.assertEqual(self.vehicle.current_status, 'running') # speed > 2

        # Test offline status due to stale data
        old_time = (fields.Datetime.now() - timedelta(minutes=20)).strftime('%Y-%m-%dT%H:%M:%SZ')
        pos_data_stale = {
            'id': 501,
            'latitude': 10.0,
            'longitude': 20.0,
            'speed': 0,
            'deviceTime': old_time,
        }
        self.vehicle._process_position(pos_data_stale)
        self.assertEqual(self.vehicle.current_status, 'offline')

    def test_parse_traccar_datetime(self):
        self.assertEqual(
            self.vehicle._parse_traccar_datetime('2026-06-06T12:00:00.125+0530'),
            '2026-06-06 06:30:00',
        )
        self.assertFalse(self.vehicle._parse_traccar_datetime('invalid timestamp'))

    def test_open_vehicle_actions(self):
        with self.assertRaises(UserError):
            self.vehicle.action_view_device_summary()
        with self.assertRaises(UserError):
            self.vehicle.action_view_current_location()

        self.vehicle.traccar_device_id = self.Device.create({'name': 'Device', 'traccar_id': 99})
        self.vehicle.write({'last_latitude': 45.0, 'last_longitude': 5.0})
        self.assertIn('openstreetmap.org', self.vehicle.action_view_current_location()['url'])
        self.config.write({'map_provider': 'google', 'google_maps_api_key': 'test-key'})
        self.assertIn('google.com', self.vehicle.action_view_current_location()['url'])
        self.assertEqual(self.vehicle.action_view_device_summary()['res_id'], self.vehicle.traccar_device_id.id)
        self.assertEqual(self.vehicle.action_view_trips()['res_model'], 'fleet.traccar.trip')
        self.assertEqual(self.vehicle.action_view_events()['res_model'], 'fleet.traccar.event')

    @patch('requests.get')
    def test_fetch_routes_and_sync_positions(self, mock_get):
        self.vehicle.traccar_device_id = self.Device.create({'name': 'Device', 'traccar_id': 99})
        mock_get.return_value.json.return_value = [{
            'id': 456,
            'deviceId': 99,
            'latitude': 45.0,
            'longitude': 5.0,
            'fixTime': fields.Datetime.now().isoformat(),
        }]

        self.vehicle.action_fetch_routes()
        self.assertTrue(self.vehicle.last_route_update)
        self.assertEqual(self.vehicle.position_count, 1)
        self.Vehicle.action_sync_all_positions()
        self.assertEqual(self.vehicle.current_status, 'idle')
        self.assertEqual(self.vehicle.position_count, 1)
        self.assertTrue(self.config.last_sync)
        mock_get.return_value.json.return_value = []
        self.Vehicle.action_sync_all_positions()
        self.assertEqual(self.vehicle.current_status, 'offline')

    @patch('requests.get')
    def test_fetch_events_deduplicates_report(self, mock_get):
        self.vehicle.traccar_device_id = self.Device.create({'name': 'Device', 'traccar_id': 99})
        mock_get.return_value.json.return_value = [{
            'id': 456,
            'deviceId': 99,
            'type': 'ignitionOn',
            'eventTime': '2026-06-06T12:00:00Z',
        }]
        self.assertEqual(self.vehicle.action_fetch_events()['res_model'], 'fleet.traccar.event')
        self.vehicle.action_fetch_events()
        self.assertEqual(self.vehicle.event_count, 1)
        self.assertEqual(self.vehicle.traccar_event_ids.event_type, 'ignitionOn')
