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
"""Tests for invoice line batch details taken from the sale order deliveries."""
from odoo.tests import tagged

from .common import PharmaDistributionCommon


@tagged('post_install', '-at_install')
class TestAccountMoveSaleLots(PharmaDistributionCommon):
    """Invoice lines show the batches allocated on the sale order delivery."""

    def test_01_invoice_line_batches_from_delivery(self):
        """Batch number, all batches and expiry come from the delivery move lines."""
        customer = self._create_approved_pharmacy(name='Invoice Lot Pharmacy')
        product = self.env['product.product'].create({
            'name': 'Invoice Lot Tablet',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'license_scope_id': self.scope_otc.id,
        })
        order = self.env['sale.order'].create({
            'partner_id': customer.partner_id.id,
            'order_line': [(0, 0, {'product_id': product.id, 'product_uom_qty': 2.0, 'price_unit': 10.0})],
        })
        order.action_confirm()
        move = order.picking_ids.move_ids
        lots = self._create_lot(product, 'INV-SO-A', days_to_expiry=200) | \
            self._create_lot(product, 'INV-SO-B', days_to_expiry=300)
        for lot in lots:
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': move.picking_id.id,
                'product_id': product.id,
                'uom_id': product.uom_id.id,
                'lot_id': lot.id,
                'quantity': 1.0,
                'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
            })
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': customer.partner_id.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': product.id,
                'quantity': 2.0,
                'price_unit': 10.0,
                'sale_line_ids': [(6, 0, order.order_line.ids)],
            })],
        })
        line = invoice.invoice_line_ids
        line._compute_pharma_lot_details()
        self.assertEqual(line.lot_ids, lots)
        self.assertEqual(line.batch_number, 'INV-SO-A, INV-SO-B')
        self.assertEqual(line.lot_id, lots[0])
        self.assertEqual(line.expiry_date, lots[0].expiration_date.date())
        self.assertEqual(invoice._get_invoiced_lot_values(), [])

    def test_02_invoice_line_without_lot(self):
        """A product line without lots keeps empty batch details."""
        partner = self.env['res.partner'].create({'name': 'No Lot Invoice Partner'})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_line_ids': [(0, 0, {'product_id': self.product_otc.id, 'quantity': 1.0, 'price_unit': 5.0})],
        })
        line = invoice.invoice_line_ids
        line._compute_pharma_lot_details()
        self.assertFalse(line.lot_ids)
        self.assertFalse(line.batch_number)
        self.assertFalse(line.expiry_date)
