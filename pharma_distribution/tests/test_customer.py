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
"""Tests for customer registration, approval workflow, blocking, and renewal."""
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tools.binary import BinaryBytes
from odoo.tests.common import TransactionCase


class TestCustomer(TransactionCase):
    """Test suite for the customer registration and qualification model."""

    def test_customer_registration_workflow_and_lock(self):
        """Verify Draft -> Request Sent -> Documents Received -> Approved, lock, and block."""
        today = fields.Date.today()
        scope = self.env['pharma.license.scope'].create({
            'name': 'Customer Test Scope',
            'code': 'cust_test',
        })
        cust = self.env['customer'].create({
            'name': 'Workflow Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'workflow@pharmacy.example',
            'pharmacy_license_no': 'DL-WF-001',
            'pharmacy_license_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacy_license_expiry': today + timedelta(days=180),
            'pharmacist_name': 'Dr. Workflow',
            'pharmacist_reg_no': 'REG-WF-01',
            'pharmacist_cert_file': b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7',
            'pharmacist_cert_expiry': today + timedelta(days=180),
            'license_scope_ids': [(6, 0, [scope.id])],
        })
        self.assertEqual(cust.state, 'draft')
        cust.action_send_request()
        self.assertEqual(cust.state, 'request_sent')
        for doc in cust.document_criterion_ids:
            doc.write({
                'document_number': 'DOC-001',
                'document_file': BinaryBytes(b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'),
                'expiry_date': today + timedelta(days=180),
            })
        cust.action_receive_documents()
        self.assertEqual(cust.state, 'documents_received')
        cust.action_approve()
        self.assertEqual(cust.state, 'approved')
        self.assertTrue(cust.partner_id.is_pharma_approved_customer)

        # Non-superuser cannot modify locked license fields after approval
        qa_user = self.env['res.users'].create({
            'name': 'QA Test User',
            'login': 'qa_test_user_cust',
            'email': 'qa_test_user_cust@example.com',
            'group_ids': [(6, 0, [self.env.ref('pharmaceutical_base.group_pharma_qa_manager').id])],
        })
        with self.assertRaises(ValidationError):
            cust.with_user(qa_user).write({'pharmacy_license_no': 'DL-TAMPER'})

        # Block and unblock
        cust.action_block()
        self.assertTrue(cust.is_blocked)
        self.assertFalse(cust.partner_id.is_pharma_approved_customer)
        cust.action_unblock()
        self.assertFalse(cust.is_blocked)
        self.assertTrue(cust.partner_id.is_pharma_approved_customer)

    def test_customer_reject_and_reset_draft(self):
        """Verify rejecting sets state to rejected and reset returns to draft."""
        cust = self.env['customer'].create({
            'name': 'Reject Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'reject@pharmacy.example',
        })
        cust.action_send_request()
        cust.write({'rejection_reason': 'Incomplete documents'})
        cust.action_reject()
        self.assertEqual(cust.state, 'rejected')
        cust.action_reset_draft()
        self.assertEqual(cust.state, 'draft')

