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
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestResConfigSettings(TransactionCase):
    """Test cases for portal dashboard and comment configuration."""

    def setUp(self):
        super().setUp()
        self.config_settings = self.env['res.config.settings']
        self.config_parameter = self.env['ir.config_parameter'].sudo()

    def test_comment_configuration(self):
        """Test comment configuration setting."""
        settings = self.config_settings.create({
            'comment_configuration': True,
        })
        settings.execute()

        self.assertTrue(
            self.config_parameter.get_bool(
                'customer_order_comment.comment_configuration'
            )
        )

    def test_is_show_recent_so_q(self):
        """Test recent quotation and sale order configuration."""
        settings = self.config_settings.create({
            'is_show_recent_so_q': True,
            'sale_count': 5,
        })
        settings.execute()

        self.assertTrue(
            self.config_parameter.get_bool(
                'portal_dashboard.is_show_recent_so_q'
            )
        )
        self.assertEqual(
            self.config_parameter.get_int(
                'portal_dashboard.sale_count'
            ),
            5
        )

    def test_is_show_recent_po_rfq(self):
        """Test recent RFQ configuration."""
        settings = self.config_settings.create({
            'is_show_recent_po_rfq': True,
            'purchase_count': 10,
        })
        settings.execute()

        self.assertTrue(
            self.config_parameter.get_bool(
                'portal_dashboard.is_show_recent_po_rfq'
            )
        )
        self.assertEqual(
            self.config_parameter.get_int(
                'portal_dashboard.purchase_count'
            ),
            10
        )

    def test_is_show_project(self):
        """Test project task configuration."""
        settings = self.config_settings.create({
            'is_show_project': True,
            'project_count': 8,
        })
        settings.execute()

        self.assertTrue(
            self.config_parameter.get_bool(
                'portal_dashboard.is_show_project'
            )
        )
        self.assertEqual(
            self.config_parameter.get_int(
                'portal_dashboard.project_count'
            ),
            8
        )

    def test_is_show_recent_invoice_bill(self):
        """Test recent invoice and bill configuration."""
        settings = self.config_settings.create({
            'is_show_recent_invoice_bill': True,
            'account_count': 6,
        })
        settings.execute()

        self.assertTrue(
            self.config_parameter.get_bool(
                'portal_dashboard.is_show_recent_invoice_bill'
            )
        )
        self.assertEqual(
            self.config_parameter.get_int(
                'portal_dashboard.account_count'
            ),
            6
        )

    def test_all_configuration_settings(self):
        """Test saving all configuration settings together."""
        settings = self.config_settings.create({
            'comment_configuration': True,
            'is_show_recent_so_q': True,
            'sale_count': 5,
            'is_show_recent_po_rfq': True,
            'purchase_count': 10,
            'is_show_project': True,
            'project_count': 8,
            'is_show_recent_invoice_bill': True,
            'account_count': 6,
        })
        settings.execute()

        bool_params = [
            'customer_order_comment.comment_configuration',
            'portal_dashboard.is_show_recent_so_q',
            'portal_dashboard.is_show_recent_po_rfq',
            'portal_dashboard.is_show_project',
            'portal_dashboard.is_show_recent_invoice_bill',
        ]
        for key in bool_params:
            self.assertTrue(
                self.config_parameter.get_bool(key),
                f"Configuration parameter {key} was not saved correctly."
            )

        int_params = {
            'portal_dashboard.sale_count': 5,
            'portal_dashboard.purchase_count': 10,
            'portal_dashboard.project_count': 8,
            'portal_dashboard.account_count': 6,
        }
        for key, expected_value in int_params.items():
            self.assertEqual(
                self.config_parameter.get_int(key),
                expected_value,
                f"Configuration parameter {key} was not saved correctly."
            )

    def test_configuration_settings_disable(self):
        """Test disabling Boolean configuration settings."""
        settings = self.config_settings.create({
            'comment_configuration': False,
            'is_show_recent_so_q': False,
            'is_show_recent_po_rfq': False,
            'is_show_project': False,
            'is_show_recent_invoice_bill': False,
        })
        settings.execute()

        boolean_fields = [
            'customer_order_comment.comment_configuration',
            'portal_dashboard.is_show_recent_so_q',
            'portal_dashboard.is_show_recent_po_rfq',
            'portal_dashboard.is_show_project',
            'portal_dashboard.is_show_recent_invoice_bill',
        ]

        for key in boolean_fields:
            self.assertFalse(
                self.config_parameter.get_bool(key),
                f"Configuration parameter {key} should be False."
            )

    def test_configuration_settings_reload(self):
        """Test retrieving saved configuration values."""
        settings = self.config_settings.create({
            'is_show_recent_so_q': True,
            'sale_count': 7,
            'is_show_recent_po_rfq': True,
            'purchase_count': 4,
        })
        settings.execute()

        new_settings = self.config_settings.create({})

        self.assertTrue(new_settings.is_show_recent_so_q)
        self.assertEqual(new_settings.sale_count, 7)
        self.assertTrue(new_settings.is_show_recent_po_rfq)
        self.assertEqual(new_settings.purchase_count, 4)

