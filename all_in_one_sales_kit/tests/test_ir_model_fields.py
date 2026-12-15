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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for ir_model_fields model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestIrModelFields(TransactionCase):
    """Test cases for ir.model.fields extension."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sale_order_model = cls.env['ir.model'].search([('model', '=', 'sale.order')], limit=1)
        cls.field_record = cls.env['ir.model.fields'].create({
            'name': 'x_test_dynamic_field',
            'field_description': 'Test Dynamic Field',
            'model_id': cls.sale_order_model.id,
            'ttype': 'char',
            'is_dynamic': True,
        })

    def test_ir_model_fields_is_dynamic(self):
        """Test is_dynamic field assignment and persistence."""
        self.assertTrue(self.field_record.is_dynamic)

        non_dynamic_field = self.env['ir.model.fields'].search([
            ('model_id', '=', self.sale_order_model.id),
            ('name', '=', 'name'),
        ], limit=1)
        if non_dynamic_field:
            self.assertFalse(non_dynamic_field.is_dynamic)

    def test_search_dynamic_fields(self):
        """Test searching fields by is_dynamic flag."""
        dynamic_fields = self.env['ir.model.fields'].search([
            ('model_id', '=', self.sale_order_model.id),
            ('is_dynamic', '=', True),
        ])
        self.assertIn(self.field_record, dynamic_fields)
