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
"""Tests for the Settings option deciding what an expired customer license does."""
from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import PharmaDistributionCommon


@tagged('post_install', '-at_install')
class TestExpiredLicenseAction(PharmaDistributionCommon):
    """Block, Warning and No Action on sale orders and deliveries."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls._create_approved_pharmacy(
            name='Expired License Pharmacy', street='9 Expiry Road', city='Thrissur')
        cls.partner = cls.customer.partner_id
        cls.customer.sudo().write({
            'pharmacy_license_expiry': cls.today - timedelta(days=1)})

    def _set_action(self, action):
        self.env.company.pharma_expired_license_action = action

    def _create_order(self):
        return self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product_otc.id, 'product_uom_qty': 1.0})],
        })

    def test_01_default_is_block(self):
        """New companies block, as before the setting existed."""
        company = self.env['res.company'].create({'name': 'License Default Co'})
        self.assertEqual(company.pharma_expired_license_action, 'block')

    def test_02_block_refuses_confirmation(self):
        """Block: the order cannot be confirmed."""
        self._set_action('block')
        order = self._create_order()
        self.assertTrue(order.is_customer_license_expired)
        self.assertEqual(self.customer.expired_license_action, 'block')
        with self.assertRaisesRegex(ValidationError, 'Regulatory License Expired'):
            order.action_confirm()
        self.assertEqual(order.state, 'draft')

    def test_03_warning_confirms_and_logs(self):
        """Warning: the order and its delivery go on, both are logged."""
        self._set_action('warning')
        order = self._create_order()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertIn('EXPIRED customer license', order.message_ids[0].body)
        self.assertIn('Retail Drug License', order.message_ids[0].body)

        picking = order.picking_ids
        self.assertTrue(picking)
        picking._pharma_check_customer_eligibility()
        self.assertIn('EXPIRED customer license', picking.message_ids[0].body)

        # Delivery stays blocked once the setting goes back to Block.
        self._set_action('block')
        with self.assertRaisesRegex(ValidationError, 'Regulatory License Expired'):
            picking._pharma_check_customer_eligibility()

    def test_04_no_action_skips_the_check(self):
        """No Action: the order is confirmed without any warning."""
        self._set_action('none')
        order = self._create_order()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertFalse(order.message_ids.filtered(
            lambda m: 'EXPIRED customer license' in (m.body or '')))
        self.assertEqual(
            self.env['customer']._validate_partner_commercial_eligibility(
                self.partner, customer=self.customer), '')

    def test_05_other_checks_still_block(self):
        """Warning does not relax the other checks: a blocked customer stays blocked."""
        self._set_action('warning')
        self.customer.action_block()
        with self.assertRaisesRegex(ValidationError, 'BLOCKED'):
            self.env['customer']._validate_partner_commercial_eligibility(
                self.partner, customer=self.customer)

    def test_06_settings_write_company(self):
        """The Settings field writes the company value."""
        settings = self.env['res.config.settings'].create({
            'pharma_expired_license_action': 'warning'})
        settings.execute()
        self.assertEqual(self.env.company.pharma_expired_license_action, 'warning')
