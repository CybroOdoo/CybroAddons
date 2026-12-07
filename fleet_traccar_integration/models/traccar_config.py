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

import logging

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class TraccarConfig(models.Model):
    """
    Singleton configuration model for Traccar server settings.
    Access via Fleet > Configuration > Traccar Configuration.
    """
    _name = 'fleet.traccar.config'
    _description = 'Traccar Server Configuration'
    _inherit = ['mail.thread']

    name = fields.Char(default=lambda self: _('Traccar Configuration'), required=True)

    traccar_url = fields.Char(
        string='Traccar Server URL',
        required=True,
        help='e.g. http://traccar.example.com:8082 (no trailing slash)',
        tracking=True,
    )
    traccar_username = fields.Char(string='Username', required=True, tracking=True)
    traccar_password = fields.Char(string='Password', required=True)

    map_provider = fields.Selection(
        [('osm', 'OpenStreetMap (Free)'), ('google', 'Google Maps')],
        string='Map Provider',
        default='osm',
        required=True,
    )
    google_maps_api_key = fields.Char(string='Google Maps API Key')

    sync_interval_minutes = fields.Integer(
        string='Sync Interval (minutes)',
        default=2,
        help='How often the cron job polls Traccar for fresh positions.',
    )
    webhook_secret = fields.Char(
        string='Webhook Secret Token',
        groups='fleet.fleet_group_manager',
        help='Required for webhooks. Set the same X-Webhook-Token header on both Traccar forwards.',
    )

    connection_status = fields.Char(string='Connection Status', readonly=True)
    last_sync = fields.Datetime(string='Last Sync', readonly=True)

    @api.constrains('sync_interval_minutes')
    def _check_sync_interval(self):
        for config in self:
            if config.sync_interval_minutes <= 0:
                raise ValidationError(_('The sync interval must be greater than zero.'))

    @api.model_create_multi
    def create(self, vals_list):
        configs = super().create(vals_list)
        configs._update_sync_schedule()
        return configs

    def write(self, vals):
        result = super().write(vals)
        if 'sync_interval_minutes' in vals:
            self._update_sync_schedule()
        return result

    def _update_sync_schedule(self):
        config = self.search([], limit=1)
        cron = self.env.ref(
            'fleet_traccar_integration.ir_cron_sync_traccar_positions',
            raise_if_not_found=False,
        )
        if config and cron:
            cron = cron.sudo()
            schedule = {'interval_number': config.sync_interval_minutes, 'interval_type': 'minutes'}
            if any(cron[field] != value for field, value in schedule.items()):
                cron.write(schedule)

    @api.model
    def get_config(self):
        """Return the single config record, creating it if absent."""
        config = self.search([], limit=1)
        if not config:
            config = self.create({
                'traccar_url': '',
                'traccar_username': '',
                'traccar_password': '',
            })
        return config

    @api.model
    def action_open_config(self):
        """Always open the singleton record — used by the menu item."""
        config = self.get_config()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Traccar Configuration'),
            'res_model': 'fleet.traccar.config',
            'view_mode': 'form',
            'res_id': config.id,
            'target': 'current',
        }

    def copy(self, default=None):
        raise UserError(_('You cannot duplicate the Traccar configuration.'))

    def _get_auth(self):
        """Return a (username, password) tuple for Traccar API authentication.
            Raises UserError if URL or credentials are not configured."""
        self.ensure_one()
        if not self.traccar_url or not self.traccar_username:
            raise UserError(_('Please configure Traccar URL and credentials first.'))
        return (self.traccar_username, self.traccar_password)

    def _api_get(self, endpoint, params=None, timeout=15):
        """Perform a GET request against the Traccar REST API.
        Returns the JSON response. Raises UserError on connection,
        timeout, or HTTP errors."""
        self.ensure_one()
        url = self.traccar_url.rstrip('/') + endpoint
        try:
            resp = requests.get(
                url, auth=self._get_auth(), params=params, timeout=timeout,
                headers={'Accept': 'application/json'},
            )
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.ConnectionError as e:
            raise UserError(_('Cannot reach Traccar server at %s. Check the URL and network.') % self.traccar_url) from e
        except requests.exceptions.Timeout as e:
            raise UserError(_('Traccar server timed out.')) from e
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if e.response is not None else None
            if status_code == 400:
                detail = e.response.text.strip().partition('\n')[0][:300]
                raise UserError(_('Traccar rejected the request (HTTP 400): %s') % (
                    detail or _('No error details returned.'),
                )) from e
            if status_code == 401:
                raise UserError(_('Authentication failed: Invalid Username or Password.')) from e
            elif status_code == 403:
                raise UserError(_('Access denied: Your account does not have permission on the Traccar server.')) from e
            elif status_code == 404:
                raise UserError(_('Resource not found at %s. Please check the Traccar Server URL.') % url) from e
            elif status_code and status_code >= 500:
                raise UserError(_('Traccar server internal error (HTTP %s). Please check your Traccar server logs.') % status_code) from e
            else:
                raise UserError(_('Traccar API error: %s') % str(e)) from e
        except requests.exceptions.RequestException as e:
            raise UserError(_('Traccar API error: %s') % str(e)) from e

    def _api_get_safe(self, endpoint, params=None, timeout=15):
        """Like _api_get but returns None on error instead of raising.
            Used in cron jobs to avoid interrupting scheduled tasks."""
        try:
            return self._api_get(endpoint, params=params, timeout=timeout)
        except UserError as e:
            _logger.warning('Traccar API call failed for %s: %s', endpoint, e)
            return None

    def action_test_connection(self):
        """Test the connection to the Traccar server and validate credentials."""
        self.ensure_one()
        try:
            # 1. Fetch server info (public endpoint)
            server_data = self._api_get('/api/server')
            # 2. Fetch devices (authenticated endpoint — validates username and password)
            devices = self._api_get('/api/devices')

            device_count = len(devices) if isinstance(devices, list) else 0
            self.write({
                'connection_status': '✅ Connected — server v%s (%d devices)' % (
                    server_data.get('version', '?'), device_count
                ),
            })
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Connected to Traccar server successfully!'),
                    'type': 'success',
                    'sticky': False,
                },
            }
        except UserError as e:
            self.connection_status = '❌ ' + str(e)
            raise

    def action_sync_devices(self):
        """Import / update all Traccar devices into fleet.traccar.device."""
        self.ensure_one()
        devices = self._api_get('/api/devices')
        device_model = self.env['fleet.traccar.device']
        count = 0
        for d in devices:
            existing = device_model.search([('traccar_id', '=', d['id'])], limit=1)
            vals = {
                'name': d.get('name', ''),
                'traccar_id': d['id'],
                'unique_id': d.get('uniqueId', ''),
                'status': d.get('status', 'offline'),
                'category': d.get('category', ''),
            }
            if existing:
                existing.write(vals)
            else:
                device_model.create(vals)
                count += 1
        self.last_sync = fields.Datetime.now()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Devices Synced'),
                'message': _('%d new device(s) imported from Traccar.') % count,
                'type': 'success',
                'sticky': False,
            },
        }
