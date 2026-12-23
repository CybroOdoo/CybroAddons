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
"""Tests for pharma.license.scope master data and product count computation."""
from odoo.tests.common import TransactionCase


class TestPharmaLicenseScope(TransactionCase):
    """Test suite for PharmaLicenseScope model."""

    def test_license_scope_creation_and_product_count(self):
        """Verify scope creation and _compute_product_count computation."""
        scope = self.env['pharma.license.scope'].create({
            'name': 'Test Controlled Scope',
            'code': 'test_ctrl',
            'sequence': 50,
            'description': 'Test regulatory description',
        })
        self.assertEqual(scope.product_count, 0)

        self.env['product.template'].create({
            'name': 'Test Controlled Drug',
            'type': 'consu',
            'license_scope_id': scope.id,
        })
        scope.invalidate_recordset(['product_count'])
        self.assertEqual(scope.product_count, 1)

