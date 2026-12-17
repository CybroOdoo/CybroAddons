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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCallPrice(TransactionCase):
    """Test cases for Call for Price model."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.product = cls.env['product.template'].create({
            'name': 'Test Product',
            'list_price': 100.0,
        })

        cls.call_price = cls.env['call.price']

    def test_create_call_price(self):
        """Test creating a call-for-price request."""

        request = self.call_price.create({
            'first_name': 'John',
            'last_name': 'Doe',
            'product_id': self.product.id,
            'email': 'john@example.com',
            'phone': '9876543210',
            'quantity': 5,
            'message': 'Please provide the best price.',
        })

        self.assertTrue(request)
        self.assertEqual(request.first_name, 'John')
        self.assertEqual(request.last_name, 'Doe')
        self.assertEqual(request.product_id, self.product)
        self.assertEqual(request.email, 'john@example.com')
        self.assertEqual(request.phone, '9876543210')
        self.assertEqual(request.quantity, 5)
        self.assertEqual(
            request.message,
            'Please provide the best price.'
        )

    def test_default_state(self):
        """Test default state of call-for-price request."""

        request = self.call_price.create({
            'product_id': self.product.id,
        })

        self.assertEqual(request.state, 'draft')

    def test_action_done(self):
        """Test changing request state to done."""

        request = self.call_price.create({
            'product_id': self.product.id,
        })

        request.action_done()

        self.assertEqual(request.state, 'done')

    def test_action_cancel(self):
        """Test changing request state to cancel."""

        request = self.call_price.create({
            'product_id': self.product.id,
        })

        request.action_cancel()

        self.assertEqual(request.state, 'cancel')

    def test_create_form(self):
        """Test creating a request using create_form method."""

        self.call_price.create_form(
            'Alice',
            'Smith',
            self.product.id,
            '9876543210',
            'alice@example.com',
            'Need bulk pricing.',
            10
        )

        request = self.call_price.search([
            ('email', '=', 'alice@example.com')
        ], limit=1)

        self.assertTrue(request)
        self.assertEqual(request.first_name, 'Alice')
        self.assertEqual(request.last_name, 'Smith')
        self.assertEqual(request.product_id, self.product)
        self.assertEqual(request.phone, '9876543210')
        self.assertEqual(request.email, 'alice@example.com')
        self.assertEqual(request.message, 'Need bulk pricing.')
        self.assertEqual(request.quantity, 10)
        self.assertEqual(request.state, 'draft')

    def test_multiple_requests(self):
        """Test creating multiple call-for-price requests."""

        requests = self.call_price.create([
            {
                'first_name': 'John',
                'product_id': self.product.id,
                'email': 'john@example.com',
            },
            {
                'first_name': 'Jane',
                'product_id': self.product.id,
                'email': 'jane@example.com',
            },
        ])

        self.assertEqual(len(requests), 2)
        self.assertEqual(
            set(requests.mapped('first_name')),
            {'John', 'Jane'}
        )

    def test_action_done_multiple_records(self):
        """Test action_done on multiple records."""

        requests = self.call_price.create([
            {'product_id': self.product.id},
            {'product_id': self.product.id},
        ])

        requests.action_done()

        self.assertTrue(
            all(state == 'done' for state in requests.mapped('state'))
        )

    def test_action_cancel_multiple_records(self):
        """Test action_cancel on multiple records."""

        requests = self.call_price.create([
            {'product_id': self.product.id},
            {'product_id': self.product.id},
        ])

        requests.action_cancel()

        self.assertTrue(
            all(state == 'cancel' for state in requests.mapped('state'))
        )
