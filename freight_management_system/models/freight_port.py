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
import csv
import io
import logging
import re

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Public data sets, overridable with the system parameters of the same name.
UNLOCODE_URL = 'https://raw.githubusercontent.com/datasets/un-locode/main/data/code-list.csv'
OURAIRPORTS_URL = 'https://davidmegginson.github.io/ourairports-data/airports.csv'
DOWNLOAD_TIMEOUT = 120
BATCH_SIZE = 2000
COORDINATES_RE = re.compile(r'^(\d{2})(\d{2})([NS])\s+(\d{3})(\d{2})([EW])$')


def parse_unlocode_coordinates(value):
    """Convert UN/LOCODE coordinates ("5153N 00410E") to decimal degrees."""
    match = COORDINATES_RE.match((value or '').strip())
    if not match:
        return None, None
    lat_deg, lat_min, lat_hemi, lon_deg, lon_min, lon_hemi = match.groups()
    latitude = int(lat_deg) + int(lat_min) / 60
    longitude = int(lon_deg) + int(lon_min) / 60
    return (
        round(-latitude if lat_hemi == 'S' else latitude, 7),
        round(-longitude if lon_hemi == 'W' else longitude, 7),
    )


class FreightPort(models.Model):
    """World ports and airports master data with UN/LOCODE and OurAirports sync."""

    _name = 'freight.port'
    _description = 'Port / Airport'
    _order = 'name'
    _rec_names_search = ['name', 'code', 'iata_code']

    name = fields.Char(required=True, translate=True)
    code = fields.Char(
        string='UN/LOCODE', size=5, index=True,
        help="Five-character UN/LOCODE, e.g. INNSA for Nhava Sheva.")
    iata_code = fields.Char(string='IATA Code', size=3, index=True)
    icao_code = fields.Char(string='ICAO Code', size=4, index='btree_not_null')
    port_type = fields.Selection([
        ('sea', 'Seaport'),
        ('air', 'Airport'),
        ('inland', 'Inland Depot / ICD'),
        ('rail', 'Rail Terminal'),
        ('road', 'Road Border Crossing'),
    ], required=True, default='sea')
    country_id = fields.Many2one('res.country', required=True)
    state_id = fields.Many2one(
        'res.country.state', string='State', domain="[('country_id', '=', country_id)]")
    city = fields.Char()
    latitude = fields.Float(digits=(10, 7))
    longitude = fields.Float(digits=(10, 7))
    data_source = fields.Selection([
        ('manual', 'Manual'),
        ('unlocode', 'UN/LOCODE'),
        ('ourairports', 'OurAirports'),
    ], default='manual', required=True, readonly=True)
    last_synced = fields.Datetime(readonly=True)
    active = fields.Boolean(default=True)

    # a UN/LOCODE names a place, which can host both a seaport and an airport
    _code_uniq = models.UniqueIndex(
        '(code, port_type) WHERE code IS NOT NULL', "This UN/LOCODE already exists for this type of port.")
    _iata_uniq = models.UniqueIndex(
        "(iata_code) WHERE iata_code IS NOT NULL AND port_type = 'air'", "This IATA airport code already exists.")

    @api.ondelete(at_uninstall=False)
    def _unlink_except_in_use(self):
        """Prevent deleting ports referenced by shipments; suggest archiving instead."""
        Picking = self.env['stock.picking'].sudo()
        for port in self:
            count = Picking.search_count([('freight_clearance_port_id', '=', port.id)])
            if count:
                raise UserError(self.env._(
                    "This port is used by %(count)s shipment(s). Archive it instead.",
                    count=count,
                ))

    @api.depends('name', 'code', 'iata_code')
    def _compute_display_name(self):
        """Format display name with IATA code (for airports) or UN/LOCODE."""
        for port in self:
            code = port.iata_code if port.port_type == 'air' and port.iata_code else port.code or port.iata_code
            port.display_name = f"[{code}] {port.name}" if code else port.name

    @api.model
    def _sync_world_ports(self, port_types, countries=None, include_small_airports=False, overwrite=False):
        """Download public port and airport lists and create or update matching records."""
        country_by_code = {country.code: country for country in self.env['res.country'].search([])}
        allowed_codes = set(countries.mapped('code')) if countries else None
        result = {'created': 0, 'updated': 0}
        if {'sea', 'inland'} & set(port_types):
            unlocode_rows = self._download_csv(self._get_source_url('unlocode'))
            vals_list = self._parse_unlocode_rows(unlocode_rows, port_types, country_by_code, allowed_codes)
            self._merge_port_values(vals_list, 'unlocode', overwrite, result)
        if 'air' in port_types:
            airport_rows = self._download_csv(self._get_source_url('ourairports'))
            vals_list = self._parse_ourairports_rows(
                airport_rows, country_by_code, allowed_codes, include_small_airports)
            self._merge_port_values(vals_list, 'ourairports', overwrite, result)
        _logger.info("World ports sync: %(created)s created, %(updated)s updated", result)
        return result

    @api.model
    def _get_source_url(self, source):
        """Return the configured source URL or the default public dataset URL."""
        default = UNLOCODE_URL if source == 'unlocode' else OURAIRPORTS_URL
        return self.env['ir.config_parameter'].sudo().get_str(f'freight_management_system.{source}_url') or default

    @api.model
    def _download_csv(self, url):
        """Return the rows of a remote CSV file as a list of dicts."""
        try:
            response = requests.get(url, timeout=DOWNLOAD_TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as error:
            raise UserError(self.env._("Could not download %(url)s: %(error)s", url=url, error=error)) from error
        response.encoding = 'utf-8'
        return list(csv.DictReader(io.StringIO(response.text)))

    @api.model
    def _parse_unlocode_rows(self, rows, port_types, country_by_code, allowed_codes):
        """Turn UN/LOCODE rows into freight.port values."""
        state_by_key = {
            (state.country_id.code, state.code): state.id
            for state in self.env['res.country.state'].search([])
        }
        vals_list = []
        for row in rows:
            country_code = (row.get('Country') or '').strip()
            location = (row.get('Location') or '').strip()
            function = row.get('Function') or ''
            if row.get('Change') == 'X' or len(location) != 3 or country_code not in country_by_code:
                continue
            if allowed_codes is not None and country_code not in allowed_codes:
                continue
            if 'sea' in port_types and function[:1] == '1':
                port_type = 'sea'
            elif 'inland' in port_types and function[5:6] == '6':
                port_type = 'inland'
            else:
                continue
            latitude, longitude = parse_unlocode_coordinates(row.get('Coordinates'))
            vals_list.append({
                'code': country_code + location,
                'name': row.get('Name') or row.get('NameWoDiacritics') or location,
                'port_type': port_type,
                'country_id': country_by_code[country_code].id,
                'state_id': state_by_key.get((country_code, row.get('Subdivision'))) or False,
                'city': row.get('Name') or False,
                'latitude': latitude,
                'longitude': longitude,
            })
        return vals_list

    @api.model
    def _parse_ourairports_rows(self, rows, country_by_code, allowed_codes, include_small_airports):
        """Turn OurAirports rows into freight.port values."""
        airport_types = {'large_airport', 'medium_airport'}
        if include_small_airports:
            airport_types.add('small_airport')
        vals_list = []
        for row in rows:
            iata = (row.get('iata_code') or '').strip().upper()
            country_code = (row.get('iso_country') or '').strip()
            if row.get('type') not in airport_types or len(iata) != 3 or country_code not in country_by_code:
                continue
            if allowed_codes is not None and country_code not in allowed_codes:
                continue
            vals_list.append({
                'iata_code': iata,
                'icao_code': (row.get('icao_code') or row.get('gps_code') or '').strip()[:4] or False,
                'name': row.get('name') or iata,
                'port_type': 'air',
                'country_id': country_by_code[country_code].id,
                'city': row.get('municipality') or False,
                'latitude': self._to_float(row.get('latitude_deg')),
                'longitude': self._to_float(row.get('longitude_deg')),
            })
        return vals_list

    @api.model
    def _to_float(self, value):
        """Parse coordinate float safely."""
        try:
            return round(float(value), 7)
        except (TypeError, ValueError):
            return None

    @api.model
    def _merge_port_values(self, vals_list, source, overwrite, result):
        """Create missing ports and refresh existing ones in batches."""
        if not vals_list:
            return
        Port = self.with_context(active_test=False)
        if source == 'ourairports':
            key_of = lambda vals: vals['iata_code']  # noqa: E731
            existing = {port.iata_code: port for port in Port.search([('port_type', '=', 'air'), ('iata_code', '!=', False)])}
        else:
            key_of = lambda vals: (vals['code'], vals['port_type'])  # noqa: E731
            existing = {(port.code, port.port_type): port for port in Port.search([('code', '!=', False)])}
        now = fields.Datetime.now()
        seen = set()
        to_create = []
        for vals in vals_list:
            key = key_of(vals)
            if key in seen:
                continue
            seen.add(key)
            port = existing.get(key)
            if not port:
                to_create.append(dict(vals, data_source=source, last_synced=now))
                continue
            updates = {}
            for name, value in vals.items():
                current = port[name]
                if isinstance(current, models.BaseModel):
                    current = current.id
                if value not in (None, False) and (overwrite or not current) and current != value:
                    updates[name] = value
            if updates:
                updates['last_synced'] = now
                port.write(updates)
                result['updated'] += 1
        for start in range(0, len(to_create), BATCH_SIZE):
            batch = to_create[start:start + BATCH_SIZE]
            for vals in batch:
                vals['latitude'] = vals['latitude'] or 0.0
                vals['longitude'] = vals['longitude'] or 0.0
            self.create(batch)
        result['created'] += len(to_create)

