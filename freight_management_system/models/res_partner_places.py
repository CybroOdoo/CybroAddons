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
"""Real places for inquiry routes, from OpenStreetMap's Nominatim geocoder.

The browser never calls the geocoder directly: the server proxies the
search (no CSP changes, one cache, one place to switch provider). The
provider is Nominatim (https://nominatim.openstreetmap.org), which needs no
API key but allows one request per second and asks for an identifying
User-Agent. Point the system parameter ``freight_management_system.places_url`` at
a self-hosted Nominatim for heavy use, set ``freight_management_system.places_contact``
to your contact e-mail for the User-Agent, or set the URL to ``0`` to switch
place search off (free text only).

Map data © OpenStreetMap contributors (ODbL); the picker shows the credit.
"""
import logging
import re
import time
from collections import OrderedDict

import requests

from odoo import api, models

_logger = logging.getLogger(__name__)

DEFAULT_PLACES_URL = 'https://nominatim.openstreetmap.org/search'
PLACES_LIMIT = 8
PLACES_TIMEOUT = (3, 8)  # connect, read
CACHE_SIZE = 500
CACHE_TTL = 24 * 3600
# freight endpoints first: hubs, then towns, then any other address
KIND_RANK = {'port': 0, 'airport': 0, 'rail': 1, 'area': 1, 'address': 2, 'poi': 3}
PORT_NAME_KEYS = ('office', 'landuse', 'building', 'man_made', 'industrial', 'place', 'boundary', 'waterway')
POI_KEYS = ('amenity', 'shop', 'tourism', 'leisure', 'craft', 'healthcare', 'sport')
PORT_NAME = re.compile(r'\b(port|harbou?r|terminal|haven|hafen|puerto)\b', re.IGNORECASE)

_cache = OrderedDict()


def _cache_get(key):
    hit = _cache.get(key)
    if hit and hit[0] > time.time():
        _cache.move_to_end(key)
        return hit[1]
    return None


def _cache_set(key, value):
    _cache[key] = (time.time() + CACHE_TTL, value)
    _cache.move_to_end(key)
    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)


class ResPartner(models.Model):
    """Place search for the address fields: Nominatim through the server, cached and rate-limited."""
    _inherit = 'res.partner'

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------
    @api.model
    def _freight_nominatim_features(self, items):
        """Nominatim results (``format=jsonv2&addressdetails=1``) as GeoJSON-like features, the shape
        ``_freight_place_from_feature`` reads."""
        area_types = {'city': 'city', 'town': 'city', 'village': 'city', 'municipality': 'city', 'suburb': 'district',
                      'county': 'county', 'state': 'state', 'country': 'country'}
        features = []
        for item in items:
            address = item.get('address') or {}
            city = address.get('city') or address.get('town') or address.get('village') or address.get('municipality') or ''
            props = {
                'osm_type': (item.get('osm_type') or '')[:1].upper(), 'osm_id': item.get('osm_id'),
                'osm_key': item.get('category'), 'osm_value': item.get('type'),
                'name': item.get('name') or address.get('road') or '',
                'street': address.get('road') or '', 'housenumber': address.get('house_number') or '',
                'city': city, 'postcode': address.get('postcode') or '', 'state': address.get('state') or '',
                'country': address.get('country') or '', 'countrycode': address.get('country_code') or '',
            }
            if item.get('category') in ('place', 'boundary'):
                props['type'] = area_types.get(item.get('addresstype') or item.get('type'), '')
            try:
                coordinates = [float(item['lon']), float(item['lat'])]
            except (KeyError, TypeError, ValueError):
                coordinates = None
            features.append({'properties': props, 'geometry': {'coordinates': coordinates}})
        return features

    @api.model
    def _freight_place_kind(self, props):
        """airport / port / rail / area / address / poi (shops, pubs: least useful for freight)."""
        key, value, ptype = props.get('osm_key'), props.get('osm_value'), props.get('type')
        if key in POI_KEYS:
            return 'poi'
        if key == 'aeroway':
            return 'airport'
        if key in ('harbour', 'seamark') or value in ('harbour', 'port', 'ferry_terminal', 'container_terminal'):
            return 'port'
        if key in PORT_NAME_KEYS and PORT_NAME.search(props.get('name') or ''):
            return 'port'
        if key == 'railway' and value in ('station', 'halt', 'yard'):
            return 'rail'
        if key in ('place', 'boundary') and ptype in ('city', 'district', 'locality', 'county', 'state', 'country'):
            return 'area'
        return 'address'

    @api.model
    def _freight_place_from_feature(self, feature):
        props = feature.get('properties') or {}
        lon, lat = (feature.get('geometry') or {}).get('coordinates') or (None, None)
        street = ' '.join(filter(None, [props.get('street'), props.get('housenumber')]))
        city = props.get('city') or (props.get('name') if props.get('type') == 'city' else '') or ''
        name = props.get('name') or street or city
        if not name:
            return False
        country_code = (props.get('countrycode') or '').upper()
        # short label stored on the inquiry, e.g. "Port of Rotterdam, Rotterdam, NL"
        parts = [name]
        if city and city != name:
            parts.append(city)
        if country_code:
            parts.append(country_code)
        detail = [p for p in (street if street != name else '', props.get('postcode'), city if city != name else '',
                              props.get('state'), props.get('country')) if p]
        return {
            'key': f"{props.get('osm_type', '')}{props.get('osm_id', '')}",
            'name': name,
            'label': ', '.join(parts),
            'detail': ', '.join(detail),
            'street': street,
            'city': city,
            'zip': props.get('postcode') or '',
            'state': props.get('state') or '',
            'country': props.get('country') or '',
            'country_code': country_code,
            'lat': lat,
            'lon': lon,
            'kind': self._freight_place_kind(props),
        }

    @api.model
    def freight_search_places(self, term, limit=6):
        """Places matching ``term``: {'places': [...], 'error': bool}."""
        term = ' '.join((term or '').split())
        if len(term) < 3:
            return {'places': [], 'error': False}
        params = self.env['ir.config_parameter'].sudo()
        url = params.get_str('freight_management_system.places_url', DEFAULT_PLACES_URL)
        if not url or url in ('0', 'False', 'false'):
            return {'places': [], 'error': False, 'disabled': True}
        lang = (self.env.lang or 'en').replace('_', '-')
        key = (url, term.lower(), lang, limit)
        cached = _cache_get(key)
        if cached is not None:
            return {'places': cached, 'error': False}
        contact = params.get_str('freight_management_system.places_contact', '')
        try:
            response = requests.get(
                url, params={'q': term, 'format': 'jsonv2', 'addressdetails': 1, 'limit': PLACES_LIMIT},
                headers={'User-Agent': f"FreightManagement/1.0 ({contact})" if contact else "FreightManagement/1.0",
                         'Accept-Language': f"{lang},{lang[:2]};q=0.8,en;q=0.5"},
                timeout=PLACES_TIMEOUT)
            response.raise_for_status()
            features = self._freight_nominatim_features(response.json())
        except (requests.RequestException, ValueError) as error:
            _logger.warning("Freight place search failed (%s): %s", url, error)
            return {'places': [], 'error': True}
        places, seen = [], set()
        for feature in features:
            place = self._freight_place_from_feature(feature)
            if place and place['label'] not in seen:
                seen.add(place['label'])
                places.append(place)
        places.sort(key=lambda place: KIND_RANK[place['kind']])  # stable: keeps the geocoder's order within a rank
        places = places[:limit]
        _cache_set(key, places)
        return {'places': places, 'error': False}

    # ------------------------------------------------------------------
    # place -> address
    # ------------------------------------------------------------------
    @api.model
    def _freight_partner_from_place(self, place):
        """Find or create the address partner of a picked place."""
        if not place or not place.get('name'):
            return self.browse()
        Country = self.env['res.country']
        country = Country.search([('code', '=', place.get('country_code'))], limit=1) if place.get('country_code') else Country
        state = self.env['res.country.state']
        if country and place.get('state'):
            state = state.search([('country_id', '=', country.id), '|', ('name', '=ilike', place['state']),
                                  ('code', '=ilike', place['state'])], limit=1)
        domain = [('name', '=', place['name']), ('city', '=', place.get('city') or False)]
        if country:
            domain.append(('country_id', '=', country.id))
        partner = self.search(domain, limit=1)
        if partner:
            return partner
        vals = {
            'name': place['name'],
            'street': place.get('street') or False,
            'city': place.get('city') or False,
            'zip': place.get('zip') or False,
            'state_id': state.id or False,
            'country_id': country.id or False,
        }
        if 'partner_latitude' in self._fields and place.get('lat') is not None:
            vals.update(partner_latitude=place['lat'], partner_longitude=place['lon'])
        # The CRM form's default_type='opportunity' would otherwise leak into
        # res.partner.type (a different selection) and fail the create.
        return self.with_context(default_type='contact').create(vals)
