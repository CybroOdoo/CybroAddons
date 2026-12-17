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
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo import Command


@tagged('post_install', '-at_install')
class TestPortalDashboardData(TransactionCase):
    """Test cases for Portal Dashboard Data model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.dashboard_model = cls.env['portal.dashboard.data']
        cls.account_move_model = cls.env['account.move']
        cls.sale_order_model = cls.env['sale.order']
        cls.purchase_order_model = cls.env['purchase.order']

        cls.internal_group = cls.env.ref('base.group_user')
        cls.portal_group = cls.env.ref('base.group_portal')

        # Create internal user.
        cls.internal_user = cls.env['res.users'].create({
            'name': 'Test Internal User',
            'login': 'test_internal_dashboard',
            'group_ids': [
                Command.set([cls.internal_group.id]),
            ],
        })

        # Create portal partner.
        cls.portal_partner = cls.env['res.partner'].create({
            'name': 'Test Portal Partner',
            'email': 'portal@example.com',
        })

        # Create portal user.
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Test Portal User',
            'login': 'test_portal_dashboard',
            'partner_id': cls.portal_partner.id,
            'group_ids': [
                Command.set([cls.portal_group.id]),
            ],
        })

    def _patch_dashboard_models(self, invoice_value=0,
                                sale_values=None, purchase_values=None):
        """Patch search_count methods for dashboard models."""
        return (
            patch.object(
                type(self.account_move_model),
                'search_count',
                autospec=True,
                return_value=invoice_value,
            ),
            patch.object(
                type(self.sale_order_model),
                'search_count',
                autospec=True,
                side_effect=sale_values or [0, 0],
            ),
            patch.object(
                type(self.purchase_order_model),
                'search_count',
                autospec=True,
                side_effect=purchase_values or [0, 0],
            ),
        )

    # ---------------------------------------------------------
    # INTERNAL USER TESTS
    # ---------------------------------------------------------

    def test_datafetch_internal_user(self):
        """Test dashboard data for internal user."""

        user = self.internal_user

        self.assertIn(self.internal_group, user.group_ids)

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models(
                invoice_value=10,
                sale_values=[5, 2],
                purchase_values=[3, 4],
            )
        )

        with invoice_patch as mock_invoice, \
                sale_patch as mock_sale, \
                purchase_patch as mock_purchase:
            result = self.dashboard_model.with_user(user).datafetch()

        self.assertEqual(result, {
            'target': [5, 2],
            'target_po': [3, 4],
            'target_accounting': [10],
        })

        self.assertEqual(mock_invoice.call_count, 1)
        self.assertEqual(mock_sale.call_count, 2)
        self.assertEqual(mock_purchase.call_count, 2)

    def test_datafetch_internal_invoice_domain(self):
        """Test invoice search domain for internal user."""

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models()
        )

        with invoice_patch as mock_invoice, \
                sale_patch, purchase_patch:
            self.dashboard_model.with_user(
                self.internal_user
            ).datafetch()

        invoice_domain = mock_invoice.call_args.args[1]

        self.assertEqual(
            invoice_domain,
            [
                ('state', 'not in', ['draft', 'cancel']),
            ],
        )

    # ---------------------------------------------------------
    # PORTAL USER TESTS
    # ---------------------------------------------------------

    def test_datafetch_portal_user(self):
        """Test dashboard data for portal user."""

        user = self.portal_user

        self.assertIn(self.portal_group, user.group_ids)
        self.assertNotIn(self.internal_group, user.group_ids)

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models(
                invoice_value=7,
                sale_values=[4, 2],
                purchase_values=[3, 1],
            )
        )

        with invoice_patch as mock_invoice, \
                sale_patch as mock_sale, \
                purchase_patch as mock_purchase:
            result = self.dashboard_model.with_user(user).datafetch()

        self.assertEqual(result, {
            'target': [4, 2],
            'target_po': [3, 1],
            'target_accounting': [7],
        })

        self.assertEqual(mock_invoice.call_count, 1)
        self.assertEqual(mock_sale.call_count, 2)
        self.assertEqual(mock_purchase.call_count, 2)

    def test_datafetch_portal_invoice_domain(self):
        """Test invoice search domain for portal user."""

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models(invoice_value=5)
        )

        with invoice_patch as mock_invoice, \
                sale_patch, purchase_patch:
            self.dashboard_model.with_user(
                self.portal_user
            ).datafetch()

        invoice_domain = mock_invoice.call_args.args[1]

        self.assertEqual(
            invoice_domain,
            [
                ('partner_id', '=', self.portal_partner.id),
                ('state', 'not in', ['draft', 'cancel']),
            ],
        )

    # ---------------------------------------------------------
    # RETURN STRUCTURE TEST
    # ---------------------------------------------------------

    def test_datafetch_return_structure(self):
        """Test dashboard return dictionary structure."""

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models()
        )

        with invoice_patch, sale_patch, purchase_patch:
            result = self.dashboard_model.with_user(
                self.internal_user
            ).datafetch()

        self.assertIsInstance(result, dict)

        self.assertIn('target', result)
        self.assertIn('target_po', result)
        self.assertIn('target_accounting', result)

        self.assertEqual(result['target'], [0, 0])
        self.assertEqual(result['target_po'], [0, 0])
        self.assertEqual(result['target_accounting'], [0])

    # ---------------------------------------------------------
    # SALE ORDER DOMAIN TEST
    # ---------------------------------------------------------

    def test_datafetch_sale_order_domain(self):
        """Test sale order and quotation search domains."""

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models()
        )

        with invoice_patch, \
                sale_patch as mock_sale, \
                purchase_patch:
            self.dashboard_model.with_user(
                self.internal_user
            ).datafetch()

        sale_domain = mock_sale.call_args_list[0].args[1]
        quotation_domain = mock_sale.call_args_list[1].args[1]

        self.assertEqual(
            sale_domain,
            [
                ('user_id', '=', self.internal_user.id),
                ('state', 'not in', ['draft', 'sent']),
            ],
        )

        self.assertEqual(
            quotation_domain,
            [
                ('user_id', '=', self.internal_user.id),
                ('state', 'in', ['sent']),
            ],
        )

    # ---------------------------------------------------------
    # PURCHASE ORDER DOMAIN TEST
    # ---------------------------------------------------------

    def test_datafetch_purchase_order_domain(self):
        """Test purchase order and RFQ search domains."""

        invoice_patch, sale_patch, purchase_patch = (
            self._patch_dashboard_models()
        )

        with invoice_patch, sale_patch, \
                purchase_patch as mock_purchase:
            self.dashboard_model.with_user(
                self.internal_user
            ).datafetch()

        purchase_domain = mock_purchase.call_args_list[0].args[1]
        rfq_domain = mock_purchase.call_args_list[1].args[1]

        self.assertEqual(
            purchase_domain,
            [
                ('user_id', '=', self.internal_user.id),
                ('state', 'not in', ['draft', 'sent', 'to approve']),
            ],
        )

        self.assertEqual(
            rfq_domain,
            [
                ('user_id', '=', self.internal_user.id),
                ('state', 'in', ['sent', 'to approve']),
            ],
        )
