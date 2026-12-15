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
"""Test suite for field_widget model."""
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestFieldWidget(TransactionCase):
    """Test cases for field.widget model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.WidgetModel = cls.env['field.widget']
        cls.widget = cls.WidgetModel.create({
            'name': 'test_widget',
            'description': 'Test Widget Description',
        })

    def test_field_widget_creation(self):
        """Test creation of field.widget record and field values."""
        self.assertEqual(self.widget.name, 'test_widget')
        self.assertEqual(self.widget.description, 'Test Widget Description')

    def test_field_widget_rec_name(self):
        """Test display_name uses description as _rec_name."""
        self.assertEqual(self.widget.display_name, 'Test Widget Description')

    def test_field_widget_search(self):
        """Test searching field.widget records."""
        found = self.WidgetModel.search([('name', '=', 'test_widget')])
        self.assertIn(self.widget, found)
