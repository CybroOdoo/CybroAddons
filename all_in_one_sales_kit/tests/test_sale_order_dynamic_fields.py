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
"""Test suite for sale_order_dynamic_fields wizard model."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSaleOrderDynamicFields(TransactionCase):
    """Test cases for sale.order.dynamic.fields wizard."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('all_in_one_sales_kit.group_add_sale_custom_fields')
        cls.sale_order_model = cls.env['ir.model'].search([('model', '=', 'sale.order')], limit=1)
        cls.position_field = cls.env['ir.model.fields'].search([
            ('model_id', '=', cls.sale_order_model.id),
            ('name', '=', 'partner_id')
        ], limit=1)
        cls.widget = cls.env['field.widget'].search([], limit=1)

    def test_get_possible_field_types(self):
        """Test get_possible_field_types returns supported field types."""
        types = self.env['sale.order.dynamic.fields'].get_possible_field_types()
        self.assertIn(('char', 'char'), types)
        self.assertIn(('boolean', 'boolean'), types)
        self.assertIn(('integer', 'integer'), types)

    def test_set_domain(self):
        """Test set_domain returns valid model domain list."""
        wizard = self.env['sale.order.dynamic.fields'].new({
            'model_id': self.sale_order_model.id,
        })
        domain = wizard.set_domain()
        self.assertIsInstance(domain, list)

    def test_set_default(self):
        """Test _set_default returns default domain for sale.order model."""
        wizard = self.env['sale.order.dynamic.fields'].new({
            'model_id': self.sale_order_model.id,
        })
        default_domain = wizard._set_default()
        self.assertEqual(default_domain, [('id', '=', self.sale_order_model.id)])

    def test_onchange_field_type(self):
        """Test _onchange_field_type domain updates."""
        wizard = self.env['sale.order.dynamic.fields'].new()
        for ftype in ['binary', 'many2many', 'selection', 'float', 'many2one', 'char']:
            wizard.field_type = ftype
            res = wizard._onchange_field_type()
            self.assertIn('domain', res)

    def test_action_create_fields(self):
        """Test action_create_fields creates ir.model.fields and view extension."""
        field_name = 'x_test_dyn_field_unique'
        wizard = self.env['sale.order.dynamic.fields'].create({
            'name': field_name,
            'field_description': 'Test Dyn Field Desc',
            'model_id': self.sale_order_model.id,
            'field_type': 'char',
            'position_field_id': self.position_field.id,
            'position': 'after',
            'widget_id': self.widget.id if self.widget else False,
        })
        action = wizard.action_create_fields()
        self.assertEqual(action.get('type'), 'ir.actions.client')
        self.assertEqual(action.get('tag'), 'reload')

        created_field = self.env['ir.model.fields'].search([
            ('name', '=', field_name),
            ('model_id', '=', self.sale_order_model.id)
        ])
        self.assertTrue(created_field)
        self.assertTrue(created_field.is_dynamic)

    def test_action_create_fields_without_permission_raises(self):
        """Test action_create_fields raises AccessError without required group."""
        group = self.env.ref('all_in_one_sales_kit.group_add_sale_custom_fields')
        self.env.user.group_ids -= group
        wizard = self.env['sale.order.dynamic.fields'].create({
            'name': 'x_test_dyn_field_no_perm',
            'field_description': 'No Perm Desc',
            'model_id': self.sale_order_model.id,
            'field_type': 'char',
            'position_field_id': self.position_field.id,
            'position': 'after',
        })
        with self.assertRaises(AccessError):
            wizard.action_create_fields()
        self.env.user.group_ids += group

    def test_action_create_fields_invalid_model_raises(self):
        """Test action_create_fields raises UserError when model is not sale.order."""
        partner_model = self.env['ir.model'].search([('model', '=', 'res.partner')], limit=1)
        wizard = self.env['sale.order.dynamic.fields'].create({
            'name': 'x_test_dyn_field_invalid_model',
            'field_description': 'Invalid Model Desc',
            'model_id': partner_model.id,
            'field_type': 'char',
            'position_field_id': self.position_field.id,
            'position': 'after',
        })
        with self.assertRaises(UserError):
            wizard.action_create_fields()

    def test__set_default(self):
        """Alias test case for SaleOrderDynamicFields._set_default."""
        return self.test_set_default()

    def test__onchange_field_type(self):
        """Alias test case for SaleOrderDynamicFields._onchange_field_type."""
        return self.test_onchange_field_type()
