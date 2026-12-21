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
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestClearancePort(TransactionCase):
    """Tests for freight_clearance_port_id constraint, search, deletion guard, migration, and labels."""

    @classmethod
    def setUpClass(cls):
        """Create countries, partners, and sample ports for clearance port tests."""
        super().setUpClass()
        cls.country_in = cls.env.ref('base.in')
        cls.env.company.partner_id.country_id = cls.country_in
        cls.country_be = cls.env.ref('base.be')
        cls.country_ae = cls.env.ref('base.ae')

        cls.customer = cls.env['res.partner'].create({
            'name': 'Clearance Test Customer',
            'country_id': cls.country_in.id,
            'city': 'Mumbai',
        })
        cls.pickup_partner = cls.env['res.partner'].create({
            'name': 'Clearance Test Shipper',
            'country_id': cls.country_ae.id,
            'city': 'Dubai',
        })
        cls.port_sea = cls.env['freight.port'].create({
            'name': 'Nhava Sheva',
            'code': 'INNSA',
            'port_type': 'sea',
            'country_id': cls.country_in.id,
        })
        cls.port_air = cls.env['freight.port'].create({
            'name': 'Dubai International',
            'code': 'AEDXB',
            'iata_code': 'DXB',
            'port_type': 'air',
            'country_id': cls.country_ae.id,
        })

    def _create_freight_picking(self, **extra):
        """Create a minimal international freight stock.picking for testing."""
        Picking = self.env['stock.picking'].with_context(freight_shipment=True)
        vals = {
            'picking_type_id': Picking._get_freight_picking_type().id,
            'owner_id': self.customer.id,
            'pickup_partner_id': self.customer.id,  # leaves India: an export, cleared at an Indian port
            'partner_id': self.pickup_partner.id,
            'freight_mode': 'ocean',
            'freight_customs_by': 'own',
        }
        vals.update(extra)
        return Picking.create(vals)

    def test_01_constraint_port_type_matches_point(self):
        """Airport under 'port' raises ValidationError; sea under 'port' and any under 'other' succeed."""
        with self.assertRaises(ValidationError):
            self._create_freight_picking(
                freight_clearance_point='port',
                freight_clearance_port_id=self.port_air.id,
            )

        picking = self._create_freight_picking(
            freight_clearance_point='port',
            freight_clearance_port_id=self.port_sea.id,
        )
        self.assertEqual(picking.freight_clearance_port_id, self.port_sea)

        picking.write({
            'freight_clearance_point': 'other',
            'freight_clearance_port_id': self.port_air.id,
        })
        self.assertEqual(picking.freight_clearance_port_id, self.port_air)

    def test_02_onchange_clears_mismatched_port(self):
        """Changing freight_clearance_point clears an incompatible port in Form."""
        picking = self._create_freight_picking(
            freight_clearance_point='port',
            freight_clearance_port_id=self.port_sea.id,
        )
        with Form(picking.with_context(freight_shipment=True), view='freight_management_system.view_freight_shipment_form') as form:
            form.freight_clearance_point = 'airport'
            self.assertFalse(form.freight_clearance_port_id)

    def test_03_console_search_ports_600_plus_and_ranking(self):
        """console_search_ports finds Zeebrugge among 600+ ports, filters type, ranks country first, and caps at 50."""
        Port = self.env['freight.port']
        bulk = [
            {
                'name': f'Bulk Port {i:03d}',
                'code': f'ZZ{i:03d}',
                'port_type': 'sea',
                'country_id': self.country_ae.id,
            }
            for i in range(605)
        ]
        bulk.append({
            'name': 'Zeebrugge',
            'code': 'BEZEE',
            'port_type': 'sea',
            'country_id': self.country_be.id,
        })
        Port.create(bulk)

        # Finds Zeebrugge despite 600+ sea ports
        res = self.env['stock.picking'].console_search_ports(point='port', query='Zeebrugge')
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]['name'], '[BEZEE] Zeebrugge')

        # Excludes airports when point='port'
        res_air = self.env['stock.picking'].console_search_ports(point='port', query='Dubai International')
        self.assertFalse(res_air)

        # Caps at 50 even if limit=100 is requested, and ranks country_in first
        res_capped = self.env['stock.picking'].console_search_ports(
            point='port', query='', country_id=self.country_in.id, limit=100)
        self.assertEqual(len(res_capped), 50)
        self.assertEqual(res_capped[0]['id'], self.port_sea.id)

    def test_04_delete_port_in_use_blocked_and_archive_works(self):
        """Deleting a referenced port raises UserError; archiving succeeds and remains visible on shipment."""
        picking = self._create_freight_picking(
            freight_clearance_point='port',
            freight_clearance_port_id=self.port_sea.id,
        )
        with self.assertRaises(UserError):
            self.port_sea.unlink()

        self.port_sea.active = False
        self.assertEqual(picking.freight_clearance_port_id.display_name, '[INNSA] Nhava Sheva')
        self.assertFalse(
            self.env['stock.picking'].console_search_ports(point='port', query='Nhava Sheva')
        )

    def test_06_label_and_surcharge_basis_update(self):
        """Label formats as 'Name (CODE)' once, and customs surcharge basis updates when port changes."""
        picking = self._create_freight_picking(
            freight_clearance_point='port',
            freight_clearance_port_id=self.port_sea.id,
            freight_customs_fee=250.0,
        )
        self.assertEqual(picking._freight_clearance_place_label(), 'Nhava Sheva (INNSA)')
        label = picking._freight_customs_label()
        self.assertIn('Nhava Sheva (INNSA)', label)
        self.assertEqual(label.count('INNSA'), 1)

        surcharge = picking.freight_surcharge_ids.filtered(lambda s: s.source == 'customs')[:1]
        self.assertTrue(surcharge)
        self.assertIn('Nhava Sheva (INNSA)', surcharge.basis)

        picking.write({
            'freight_clearance_point': 'airport',
            'freight_clearance_port_id': self.port_air.id,
        })
        surcharge.invalidate_recordset()
        self.assertIn('Dubai International (DXB)', surcharge.basis)

