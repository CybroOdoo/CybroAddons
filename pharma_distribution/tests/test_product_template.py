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
"""Tests for product.template and product.product pharmaceutical extensions."""
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase


class TestProductTemplate(TransactionCase):
    """Test suite for storage temperature controls and license eligibility on products."""

    def test_storage_condition_display_and_constraints(self):
        """Verify storage_condition_display formatting and temperature/shelf-life constraints."""
        tmpl = self.env['product.template'].create({
            'name': 'Cold Chain Vaccine',
            'type': 'consu',
            'is_storage': True,
            'min_temperature': 2.0,
            'max_temperature': 8.0,
            'min_shelf_life_days': 30,
        })
        self.assertEqual(tmpl.storage_condition_display, 'Store 2–8°C')

        with self.assertRaises(ValidationError):
            tmpl.write({'min_temperature': 10.0, 'max_temperature': 8.0})

        with self.assertRaises(ValidationError):
            tmpl.write({'min_shelf_life_days': -5})

    def test_check_partner_license_eligibility(self):
        """Verify check_partner_license_eligibility on product.template and product.product."""
        scope_otc = self.env['pharma.license.scope'].create({
            'name': 'OTC Test Scope',
            'code': 'otc_test',
        })
        scope_rx = self.env['pharma.license.scope'].create({
            'name': 'Rx Test Scope',
            'code': 'rx_test',
        })
        tmpl = self.env['product.template'].create({
            'name': 'Rx Medicine',
            'type': 'consu',
            'license_scope_id': scope_rx.id,
        })
        product = tmpl.product_variant_id

        partner = self.env['res.partner'].create({'name': 'Test Partner'})
        eligible, _reason = product.check_partner_license_eligibility(partner)
        self.assertFalse(eligible)

        partner.sudo().write({'license_scope_ids': [(6, 0, [scope_otc.id])]})
        eligible, _reason = product.check_partner_license_eligibility(partner)
        self.assertFalse(eligible)

        partner.sudo().write({'license_scope_ids': [(6, 0, [scope_rx.id])]})
        eligible, _reason = product.check_partner_license_eligibility(partner)
        self.assertTrue(eligible)

