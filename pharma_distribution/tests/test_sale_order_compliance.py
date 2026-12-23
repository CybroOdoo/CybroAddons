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
"""Tests for sale order customer, license, disposal-lot and credit checks."""
import re

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import PharmaDistributionCommon


@tagged('post_install', '-at_install')
class TestSaleOrderCompliance(PharmaDistributionCommon):
    """Sale order enforcement of the pharmaceutical customer qualification."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls._create_approved_pharmacy(
            name='SO Compliance Pharmacy', street='5 Pharma Street', city='Kochi')
        cls.partner = cls.customer.partner_id
        cls.product_lot = cls.env['product.product'].create({
            'name': 'SO Lot Tracked Tablet',
            'type': 'consu',
            'is_storable': True,
            'tracking': 'lot',
            'list_price': 25.0,
            'license_scope_id': cls.scope_otc.id,
        })

    def _create_order(self, product=None, partner=None, **line_extra):
        line = {'product_id': (product or self.product_otc).id, 'product_uom_qty': 1.0}
        line.update(line_extra)
        return self.env['sale.order'].create({
            'partner_id': (partner or self.partner).id,
            'order_line': [(0, 0, line)],
        })

    def test_01_approved_customers_and_license_alerts(self):
        """Approved, non-blocked customers are selectable and their license alerts are shown."""
        order = self._create_order()
        self.assertIn(self.partner, order.approved_customer_ids)
        self.assertFalse(order.is_customer_license_expired)
        self.assertEqual(order._onchange_partner_id_check_pharma_license(), {})

        stranger = self.env['res.partner'].create({'name': 'SO Stranger'})
        draft = self.env['sale.order'].new({'partner_id': stranger.id})
        draft._compute_customer_license_alerts()
        self.assertFalse(draft.is_customer_license_expired)
        self.assertFalse(draft.customer_expired_license_info)

        self.customer.action_block()
        order.invalidate_recordset(['approved_customer_ids'])
        self.assertNotIn(self.partner, order.approved_customer_ids)
        with self.assertRaisesRegex(ValidationError, 'BLOCKED'):
            self._create_order()

    def test_02_unlicensed_shipping_address_blocked(self):
        """A delivery address different from the licensed address blocks the order."""
        other = self.env['res.partner'].create({
            'name': 'Branch', 'parent_id': self.partner.id, 'type': 'delivery',
            'street': '77 Other Road', 'city': 'Kochi',
        })
        with self.assertRaisesRegex(ValidationError, 'Unlicensed Shipping Address'):
            self.env['sale.order'].create({
                'partner_id': self.partner.id,
                'partner_shipping_id': other.id,
            })

    def test_03_confirmation_blocks_scope_lost_after_quotation(self):
        """Confirmation rechecks license scopes changed after the quotation was saved."""
        order = self._create_order()
        self.customer.write({'license_scope_ids': [(6, 0, [self.scope_rx.id])]})
        with self.assertRaisesRegex(ValidationError, 'License Scope & Product Category Mismatch'):
            order.action_confirm()
        with self.assertRaises(ValidationError):
            self.env['sale.order'].new({})._validate_pharma_order_confirmation()

    def test_04_line_onchange_warns_and_constraint_blocks(self):
        """Selecting an unlicensed product warns; saving it is blocked."""
        order = self._create_order()
        line = self.env['sale.order.line'].new({'order_id': order.id, 'product_id': self.product_rx.id})
        res = line._onchange_product_id_check_pharma_license()
        self.assertIn('warning', res)
        ok_line = self.env['sale.order.line'].new({'order_id': order.id, 'product_id': self.product_otc.id})
        self.assertEqual(ok_line._onchange_product_id_check_pharma_license(), {})
        empty_line = self.env['sale.order.line'].new({'order_id': order.id})
        self.assertEqual(empty_line._onchange_product_id_check_pharma_license(), {})
        with self.assertRaisesRegex(ValidationError, 'does not hold a valid license'):
            order.order_line[0].product_id = self.product_rx

    def test_05_lot_in_disposal_location_blocked(self):
        """Lots in the warehouse disposal location cannot be sold."""
        dispose_loc = self.warehouse._get_or_create_dispose_location()
        lot = self._create_lot(self.product_lot, 'SO-LOT-001')
        line_model = self.env['sale.order.line']
        self.assertFalse(line_model._is_lot_in_disposal_location(False))
        self.assertFalse(line_model._is_lot_in_disposal_location(lot))

        order = self._create_order(self.product_lot, lot_id=lot.id)
        line = order.order_line
        line.product_id = self.product_otc
        line._onchange_product_id_check_pharma_license()
        self.assertFalse(line.lot_id)
        line.write({'product_id': self.product_lot.id, 'lot_id': lot.id})

        self.env['stock.quant']._update_available_quantity(self.product_lot, dispose_loc, 5.0, lot_id=lot)
        self.assertTrue(line._is_lot_in_disposal_location(lot))
        with self.assertRaisesRegex(ValidationError, 'Lot in Disposal Location'):
            order.action_confirm()
        with self.assertRaisesRegex(ValidationError, 'disposal location'):
            self._create_order(self.product_lot, lot_id=lot.id)

    def test_06_credit_limit_blocks_confirmation(self):
        """An order beyond the partner credit limit cannot be confirmed."""
        order = self._create_order(product_uom_qty=10.0, price_unit=100.0)
        self.partner.credit_limit = 50.0
        with self.assertRaisesRegex(ValidationError, 'Credit Limit Exceeded'):
            order.action_confirm()
        self.partner.credit_limit = 0.0
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_07_delivery_coas_from_order(self):
        """The CoA button needs deliveries with lots, then lists one CoA per batch."""
        draft = self._create_order(self.product_lot)
        with self.assertRaisesRegex(UserError, 'No delivery orders'):
            draft.action_view_delivery_coas()
        draft.action_confirm()
        picking = draft.picking_ids
        short_so = f"{int(re.search(r'(\d+)$', draft.name).group(1)):03d}"
        self.assertTrue(picking.name.endswith(f'/{short_so}'))
        with self.assertRaisesRegex(UserError, 'No batches/lots'):
            draft.action_view_delivery_coas()

        lot = self._create_lot(self.product_lot, 'SO-COA-001')
        move = picking.move_ids
        self.env['stock.move.line'].create({
            'move_id': move.id,
            'picking_id': picking.id,
            'product_id': self.product_lot.id,
            'uom_id': self.product_lot.uom_id.id,
            'lot_id': lot.id,
            'quantity': 1.0,
            'location_id': move.location_id.id,
            'location_dest_id': move.location_dest_id.id,
        })
        draft._compute_delivery_coa_count()
        self.assertEqual(draft.coa_count, 1)
        action = draft.action_view_delivery_coas()
        coa = self.env['pharma.coa'].search(action['domain'])
        self.assertEqual(coa.lot_id, lot)
