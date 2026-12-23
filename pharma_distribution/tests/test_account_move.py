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
"""Tests for account.move and account.move.line pharmaceutical lot tracking."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class TestAccountMove(TransactionCase):
    """Test suite for AccountMoveLine lot_id -> batch/mfg/expiry computation."""

    def test_account_move_line_lot_details(self):
        """Verify assigning lot_id on account.move.line computes batch, mfg, and expiry dates."""
        partner = self.env['res.partner'].create({'name': 'Invoice Test Partner'})
        product = self.env['product.product'].create({
            'name': 'Invoiced Medicine',
            'type': 'consu',
            'tracking': 'lot',
        })
        today = fields.Date.today()
        lot = self.env['stock.lot'].create({
            'name': 'LOT-INV-001',
            'product_id': product.id,
            'manufacture_date': today - timedelta(days=15),
            'expiration_date': fields.Datetime.to_datetime(today + timedelta(days=365)),
        })
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'quantity': 2.0,
                'price_unit': 50.0,
            })],
        })
        line = move.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product')[:1]
        line.lot_id = lot
        line._compute_pharma_lot_details()
        self.assertEqual(line.batch_number, 'LOT-INV-001')
        self.assertEqual(line.manufacturing_date, today - timedelta(days=15))
        self.assertEqual(line.expiry_date, today + timedelta(days=365))

