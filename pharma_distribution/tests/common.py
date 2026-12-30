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
"""Shared fixtures for pharmaceutical distribution tests."""
from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase

GIF_B64 = b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'


class PharmaDistributionCommon(TransactionCase):
    """Common fixtures: license scopes, products, warehouse and approved customers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.future = cls.today + timedelta(days=180)
        cls.Customer = cls.env['customer']
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.customer_location = cls.env.ref('stock.stock_location_customers')
        cls.scope_otc = cls.env['pharma.license.scope'].create({
            'name': 'Common OTC', 'code': 'common_otc'})
        cls.scope_rx = cls.env['pharma.license.scope'].create({
            'name': 'Common Rx', 'code': 'common_rx'})
        cls.product_otc = cls.env['product.product'].create({
            'name': 'Common OTC Tablet',
            'type': 'consu',
            'is_storable': True,
            'list_price': 10.0,
            'license_scope_id': cls.scope_otc.id,
        })
        cls.product_rx = cls.env['product.product'].create({
            'name': 'Common Rx Tablet',
            'type': 'consu',
            'is_storable': True,
            'list_price': 10.0,
            'license_scope_id': cls.scope_rx.id,
        })

    @classmethod
    def _pharmacy_vals(cls, **extra):
        """Return complete pharmacy registration values."""
        vals = {
            'name': 'Common Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'common@pharmacy.example',
            'pharmacy_license_no': 'DL-COMMON-001',
            'pharmacy_license_file': GIF_B64,
            'pharmacy_license_expiry': cls.future,
            'pharmacist_name': 'Dr. Common',
            'pharmacist_reg_no': 'REG-COMMON-01',
            'pharmacist_cert_file': GIF_B64,
            'pharmacist_cert_expiry': cls.future,
            'license_scope_ids': [(6, 0, [cls.scope_otc.id])],
        }
        vals.update(extra)
        return vals

    @classmethod
    def _create_approved_pharmacy(cls, **extra):
        """Create a pharmacy registration and take it through approval."""
        cust = cls.env['customer'].create(cls._pharmacy_vals(**extra))
        cust.action_send_request()
        cust.action_receive_documents()
        cust.action_approve()
        return cust

    @classmethod
    def _create_lot(cls, product, name, days_to_expiry=365, **extra):
        """Create a lot of the product expiring after the given number of days."""
        vals = {
            'name': name,
            'product_id': product.id,
            'expiration_date': fields.Datetime.now() + timedelta(days=days_to_expiry),
        }
        vals.update(extra)
        return cls.env['stock.lot'].create(vals)

    def _create_outgoing_picking(self, product, lot=None, qty=1.0, partner=None, dest=None):
        """Create an outgoing delivery with one move line (optionally lot tracked)."""
        dest = dest or self.customer_location
        picking = self.env['stock.picking'].create({
            'partner_id': partner.id if partner else False,
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock_location.id,
            'location_dest_id': dest.id,
        })
        move = self.env['stock.move'].create({
            'product_id': product.id,
            'product_uom': product.uom_id.id,
            'product_uom_qty': qty,
            'picking_id': picking.id,
            'location_id': self.stock_location.id,
            'location_dest_id': dest.id,
        })
        if lot:
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'picking_id': picking.id,
                'product_id': product.id,
                'product_uom_id': product.uom_id.id,
                'lot_id': lot.id,
                'quantity': qty,
                'location_id': self.stock_location.id,
                'location_dest_id': dest.id,
            })
        return picking
