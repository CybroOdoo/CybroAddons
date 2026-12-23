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
"""Tests for lot expiry search, disposal detection, expiry sync and the disposal cron."""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import PharmaDistributionCommon


@tagged('post_install', '-at_install')
class TestStockLotDisposal(PharmaDistributionCommon):
    """Expired lot handling and automatic moves to the disposal location."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_lot = cls.env['product.product'].create({
            'name': 'Disposal Lot Vial',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'use_expiration_date': True,
        })
        cls.dispose_loc = cls.warehouse._get_or_create_dispose_location()

    def _qty(self, lot, location):
        return self.env['stock.quant']._get_available_quantity(self.product_lot, location, lot_id=lot)

    def test_01_search_is_expired(self):
        """The is_expired search supports =, !=, in and not in."""
        expired = self._create_lot(self.product_lot, 'SRCH-EXP-001', days_to_expiry=-3)
        valid = self._create_lot(self.product_lot, 'SRCH-OK-001', days_to_expiry=100)
        Lot = self.env['stock.lot']
        for domain, in_expired in (
            ([('is_expired', '=', True)], True),
            ([('is_expired', '!=', True)], False),
            ([('is_expired', 'in', [True])], True),
            ([('is_expired', 'not in', [True])], False),
        ):
            found = Lot.search(domain + [('product_id', '=', self.product_lot.id)])
            self.assertEqual(expired in found, in_expired, domain)
            self.assertEqual(valid in found, not in_expired, domain)

    def test_02_has_stock_to_dispose(self):
        """Expired stock outside the disposal location is pending until it is moved."""
        valid = self._create_lot(self.product_lot, 'HSD-OK-001', days_to_expiry=100)
        self.env['stock.quant']._update_available_quantity(self.product_lot, self.stock_location, 3.0, lot_id=valid)
        self.assertFalse(valid.has_stock_to_dispose)

        expired = self._create_lot(self.product_lot, 'HSD-EXP-001', days_to_expiry=-3)
        self.assertEqual(expired.lot_status, 'disposal')
        self.env['stock.quant']._update_available_quantity(self.product_lot, self.stock_location, 4.0, lot_id=expired)
        expired.invalidate_recordset(['has_stock_to_dispose'])
        self.assertTrue(expired.has_stock_to_dispose)
        Lot = self.env['stock.lot']
        self.assertIn(expired, Lot.search([('has_stock_to_dispose', '=', True)]))
        self.assertNotIn(expired, Lot.search([('has_stock_to_dispose', '!=', True)]))

        expired._action_move_to_disposal()
        self.assertEqual(self._qty(expired, self.dispose_loc), 4.0)
        expired.invalidate_recordset(['has_stock_to_dispose'])
        self.assertFalse(expired.has_stock_to_dispose)
        self.assertNotIn(expired, Lot.search([('has_stock_to_dispose', '=', True)]))

    def test_03_expiring_by_write_moves_stock(self):
        """Writing a past expiry on a lot in stock moves it to disposal and marks it."""
        lot = self._create_lot(self.product_lot, 'WRT-EXP-001', days_to_expiry=100, lot_status='released')
        self.env['stock.quant']._update_available_quantity(self.product_lot, self.stock_location, 6.0, lot_id=lot)
        lot._action_move_to_disposal()
        self.assertEqual(self._qty(lot, self.stock_location), 6.0)

        lot.write({'expiration_date': fields.Datetime.now() - timedelta(days=1)})
        self.assertEqual(lot.expiry_date, fields.Date.today() - timedelta(days=1))
        self.assertEqual(self._qty(lot, self.stock_location), 0.0)
        self.assertEqual(self._qty(lot, self.dispose_loc), 6.0)
        self.assertEqual(lot.lot_status, 'disposal')
        self.assertTrue(lot.message_ids.filtered(lambda m: 'Moved to Disposal' in (m.body or '')))

    def test_04_expiry_date_sync(self):
        """expiry_date and expiration_date are kept in step on create and write."""
        exp_day = fields.Date.today() + timedelta(days=50)
        lot = self.env['stock.lot'].create({
            'name': 'SYNC-001', 'product_id': self.product_lot.id, 'expiry_date': exp_day,
        })
        self.assertEqual(lot.expiration_date.date(), exp_day)
        lot.write({'expiry_date': False})
        self.assertFalse(lot.expiration_date)

    def test_05_cron_moves_expired_stock(self):
        """The disposal cron moves stock of already expired lots to the disposal location."""
        lot = self._create_lot(self.product_lot, 'CRON-EXP-001', days_to_expiry=-1)
        self.env['stock.quant']._update_available_quantity(self.product_lot, self.stock_location, 2.0, lot_id=lot)
        self.env['stock.lot']._cron_move_expired_lots_to_disposal()
        self.assertEqual(self._qty(lot, self.stock_location), 0.0)
        self.assertEqual(self._qty(lot, self.dispose_loc), 2.0)
