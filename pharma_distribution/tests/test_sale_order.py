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
"""Tests for sale.order and sale.order.line pharmaceutical license enforcement."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tools.binary import BinaryBytes
from odoo.tests.common import TransactionCase


class TestSaleOrder(TransactionCase):
    """Test suite for SaleOrder customer approval and license scope checks."""

    def test_sale_order_blocks_unapproved_and_unauthorized_scope(self):
        """Verify SaleOrder blocks unapproved customers and unauthorized license scopes."""
        today = fields.Date.today()
        scope_otc = self.env['pharma.license.scope'].create({'name': 'SO OTC', 'code': 'so_otc'})
        scope_rx = self.env['pharma.license.scope'].create({'name': 'SO Rx', 'code': 'so_rx'})

        prod_otc = self.env['product.product'].create({
            'name': 'OTC Tablet',
            'type': 'consu',
            'license_scope_id': scope_otc.id,
        })
        prod_rx = self.env['product.product'].create({
            'name': 'Rx Tablet',
            'type': 'consu',
            'license_scope_id': scope_rx.id,
        })

        unapproved_partner = self.env['res.partner'].create({'name': 'Unapproved Partner'})
        with self.assertRaises(UserError):
            self.env['sale.order'].create({
                'partner_id': unapproved_partner.id,
                'order_line': [(0, 0, {'product_id': prod_otc.id, 'product_uom_qty': 1.0})],
            })

        cust = self.env['customer'].create({
            'name': 'SO Approved Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'so_approved@pharmacy.example',
            'pharmacy_license_no': 'DL-SO-001',
            'pharmacy_license_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacy_license_expiry': today + timedelta(days=180),
            'pharmacist_name': 'Dr. SO',
            'pharmacist_reg_no': 'REG-SO-01',
            'pharmacist_cert_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacist_cert_expiry': today + timedelta(days=180),
            'license_scope_ids': [(6, 0, [scope_otc.id])],
        })
        cust.action_send_request()
        for doc in cust.document_criterion_ids:
            doc.write({
                'document_number': 'DOC-SO-001',
                'document_file': BinaryBytes(b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'),
                'expiry_date': today + timedelta(days=180),
            })
        cust.action_receive_documents()
        cust.action_approve()

        # Unauthorized scope is blocked on save/create
        with self.assertRaises(ValidationError):
            self.env['sale.order'].create({
                'partner_id': cust.partner_id.id,
                'order_line': [(0, 0, {'product_id': prod_rx.id, 'product_uom_qty': 1.0})],
            })

        # Authorized scope confirms cleanly
        so_ok = self.env['sale.order'].create({
            'partner_id': cust.partner_id.id,
            'order_line': [(0, 0, {'product_id': prod_otc.id, 'product_uom_qty': 1.0})],
        })
        so_ok.action_confirm()
        self.assertEqual(so_ok.state, 'sale')

