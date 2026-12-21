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
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.freight_management_system.models.freight_port import (
    OURAIRPORTS_URL,
    UNLOCODE_URL,
    parse_unlocode_coordinates,
)

UNLOCODE_SAMPLE = """Change,Country,Location,Name,NameWoDiacritics,Subdivision,Status,Function,Date,IATA,Coordinates,Remarks
,ZZ,AAA,Nowhere,Nowhere,,AI,1-------,0101,,0000N 00000E,
,IN,ZZS,Testport Sea,Testport Sea,MH,AI,1--4----,0101,,1857N 07250E,
,IN,ZZI,Testdepot,Testdepot,,AI,--3--6--,0101,,2830N 07712E,
,IN,ZZR,Road Only,Road Only,,AI,--3-----,0101,,,
X,IN,ZZX,Removed Port,Removed Port,,AI,1-------,0101,,,
,AE,ZZJ,Test Jebel,Test Jebel,DU,AI,1-------,0101,,2500N 05503E,
"""

OURAIRPORTS_SAMPLE = """"id","ident","type","name","latitude_deg","longitude_deg","elevation_ft","continent","iso_country","iso_region","municipality","scheduled_service","icao_code","iata_code","gps_code","local_code","home_link","wikipedia_link","keywords"
1,"VAZZ","large_airport","Test International Airport",18.95,72.85,37,"AS","IN","IN-MH","Testport","yes","VAZZ","ZZA",,,,,
2,"VAZY","small_airport","Test Strip",18.1,72.1,10,"AS","IN","IN-MH","Village","no",,"ZZB",,,,,
3,"VAZX","heliport","Test Heliport",18.2,72.2,10,"AS","IN","IN-MH","Village","no",,"ZZC",,,,,
4,"VAZW","medium_airport","No IATA Airport",18.3,72.3,10,"AS","IN","IN-MH","Village","no","VAZW",,,,,,
5,"OMZZ","medium_airport","Test Gulf Airport",25.0,55.0,10,"AS","AE","AE-DU","Dubai","yes","OMZZ","ZZD",,,,,
"""


@tagged('post_install', '-at_install')
class TestFreightPortSync(BaseCommon):
    """Tests for UN/LOCODE & OurAirports sync and the import wizard."""

    _test_user_groups = ('base.group_user', 'stock.group_stock_manager')

    def _fake_download(self, url):
        """Return sample UN/LOCODE or OurAirports CSV rows without network access."""
        text = UNLOCODE_SAMPLE if url == UNLOCODE_URL else OURAIRPORTS_SAMPLE
        self.assertIn(url, (UNLOCODE_URL, OURAIRPORTS_URL))
        return list(csv.DictReader(io.StringIO(text)))

    def _sync(self, *args, **kwargs):
        """Run _sync_world_ports with mocked CSV downloads."""
        Port = self.env['freight.port']
        with patch.object(type(Port), '_download_csv', lambda _self, url: self._fake_download(url)):
            return Port._sync_world_ports(*args, **kwargs)

    def _ports(self, **domain):
        """Search freight.port records matching keyword field filters."""
        return self.env['freight.port'].search([(key, '=', value) for key, value in domain.items()])

    def test_parse_coordinates(self):
        """UN/LOCODE coordinates parse to decimal degrees."""
        self.assertEqual(parse_unlocode_coordinates('5153N 00410E'), (51.8833333, 4.1666667))
        self.assertEqual(parse_unlocode_coordinates('3352S 15112W'), (-33.8666667, -151.2))
        self.assertEqual(parse_unlocode_coordinates(''), (None, None))
        self.assertEqual(parse_unlocode_coordinates('garbage'), (None, None))

    def test_sync_seaports_inland_airports(self):
        """Sync creates seaports, ICDs, and IATA airports while skipping invalid rows."""
        result = self._sync(['sea', 'inland', 'air'])
        sea = self._ports(code='INZZS', port_type='sea')
        self.assertEqual(sea.name, 'Testport Sea')
        self.assertEqual(sea.country_id, self.env.ref('base.in'))
        self.assertEqual(sea.data_source, 'unlocode')
        self.assertAlmostEqual(sea.latitude, 18.95)
        self.assertAlmostEqual(sea.longitude, 72.8333333)
        self.assertTrue(self._ports(code='INZZI', port_type='inland'))
        self.assertFalse(self._ports(code='INZZR'))
        self.assertFalse(self._ports(code='INZZX'))
        self.assertFalse(self._ports(code='ZZAAA'))

        airport = self._ports(iata_code='ZZA', port_type='air')
        self.assertEqual(airport.name, 'Test International Airport')
        self.assertEqual(airport.icao_code, 'VAZZ')
        self.assertEqual(airport.city, 'Testport')
        self.assertFalse(self._ports(iata_code='ZZB'))
        self.assertFalse(self._ports(iata_code='ZZC'))
        self.assertFalse(self._ports(name='No IATA Airport'))
        self.assertEqual(result['created'], 5)
        self.assertEqual(self._sync(['sea', 'inland', 'air'])['created'], 0)

    def test_country_filter_and_small_airports(self):
        """Country and small-airport filters restrict imported rows."""
        result = self._sync(['sea', 'air'], countries=self.env.ref('base.ae'), include_small_airports=True)
        self.assertEqual(result['created'], 2)
        self.assertTrue(self._ports(code='AEZZJ', port_type='sea'))
        self.assertTrue(self._ports(iata_code='ZZD'))
        self.assertFalse(self._ports(code='INZZS'))
        self.assertEqual(self._sync(['air'], include_small_airports=True)['created'], 2)
        self.assertTrue(self._ports(iata_code='ZZB'))

    def test_same_locode_for_seaport_and_airport(self):
        """A UN/LOCODE can host both a seaport and an airport without overwriting unless requested."""
        airport = self.env['freight.port'].create({
            'name': 'Old Test Airport', 'code': 'INZZS', 'iata_code': 'ZZA', 'port_type': 'air',
            'country_id': self.env.ref('base.in').id,
        })
        self._sync(['sea', 'air'])
        self.assertEqual(airport.port_type, 'air')
        self.assertEqual(airport.name, 'Old Test Airport')
        self.assertEqual(airport.icao_code, 'VAZZ')
        self.assertEqual(len(self._ports(code='INZZS')), 2)
        self._sync(['air'], overwrite=True)
        self.assertEqual(airport.name, 'Test International Airport')

    def test_import_wizard(self):
        """Import wizard runs sync and returns display_notification."""
        wizard = self.env['freight.port.import'].create({
            'import_sea': True, 'import_air': False, 'country_ids': [(6, 0, self.env.ref('base.in').ids)],
        })
        with patch.object(type(self.env['freight.port']), '_download_csv',
                          lambda _self, url: self._fake_download(url)):
            action = wizard.action_import()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertTrue(self._ports(code='INZZS'))
        self.assertFalse(self._ports(iata_code='ZZA'))

