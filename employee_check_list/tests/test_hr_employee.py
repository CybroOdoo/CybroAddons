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

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestEmployeeChecklist(TransactionCase):
    """Test suite for Employee Checklist functionality."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Create two entry checklists and two exit checklists
        cls.entry_checklist_1 = cls.env['employee.checklist'].create({
            'name': 'Test Entry Checklist 1',
            'document_type': 'entry',
        })
        cls.entry_checklist_2 = cls.env['employee.checklist'].create({
            'name': 'Test Entry Checklist 2',
            'document_type': 'entry',
        })
        cls.exit_checklist_1 = cls.env['employee.checklist'].create({
            'name': 'Test Exit Checklist 1',
            'document_type': 'exit',
        })
        cls.exit_checklist_2 = cls.env['employee.checklist'].create({
            'name': 'Test Exit Checklist 2',
            'document_type': 'exit',
        })

        # Create Employee
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee',
        })

    def test_entry_exit_progress_and_unlink(self):
        """Test document attachment, progress updates, and partial unlinking."""
        total_entry = self.env['employee.checklist'].search_count(
            [('document_type', '=', 'entry')],
        )
        total_exit = self.env['employee.checklist'].search_count(
            [('document_type', '=', 'exit')],
        )
        expected_entry_1 = round(100.0 / total_entry, 2)
        expected_entry_2 = round(200.0 / total_entry, 2)
        expected_exit_1 = round(100.0 / total_exit, 2)
        expected_exit_2 = round(200.0 / total_exit, 2)

        # Initial progress should be 0
        self.assertEqual(self.employee.entry_progress, 0.0)
        self.assertEqual(self.employee.exit_progress, 0.0)

        # Create first entry document
        doc_entry_1 = self.env['hr.employee.document'].create({
            'name': 'Entry Doc 1',
            'document_id': self.entry_checklist_1.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.entry_checklist_1, self.employee.entry_checklist_ids)
        self.assertEqual(self.employee.entry_progress, expected_entry_1)

        # Create second entry document
        doc_entry_2 = self.env['hr.employee.document'].create({
            'name': 'Entry Doc 2',
            'document_id': self.entry_checklist_2.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.entry_checklist_2, self.employee.entry_checklist_ids)
        self.assertEqual(self.employee.entry_progress, expected_entry_2)

        # Unlink only the first entry document: entry_checklist_2 must remain!
        doc_entry_1.unlink()
        self.assertNotIn(
            self.entry_checklist_1, self.employee.entry_checklist_ids,
        )
        self.assertIn(
            self.entry_checklist_2, self.employee.entry_checklist_ids,
        )
        self.assertEqual(self.employee.entry_progress, expected_entry_1)

        # Unlink the second entry document
        doc_entry_2.unlink()
        self.assertNotIn(
            self.entry_checklist_2, self.employee.entry_checklist_ids,
        )
        self.assertEqual(self.employee.entry_progress, 0.0)

        # Create first and second exit documents
        doc_exit_1 = self.env['hr.employee.document'].create({
            'name': 'Exit Doc 1',
            'document_id': self.exit_checklist_1.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.exit_checklist_1, self.employee.exit_checklist_ids)
        self.assertEqual(self.employee.exit_progress, expected_exit_1)

        doc_exit_2 = self.env['hr.employee.document'].create({
            'name': 'Exit Doc 2',
            'document_id': self.exit_checklist_2.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.exit_checklist_2, self.employee.exit_checklist_ids)
        self.assertEqual(self.employee.exit_progress, expected_exit_2)

        # Unlink only the first exit document: exit_checklist_2 must remain!
        doc_exit_1.unlink()
        self.assertNotIn(
            self.exit_checklist_1, self.employee.exit_checklist_ids,
        )
        self.assertIn(
            self.exit_checklist_2, self.employee.exit_checklist_ids,
        )
        self.assertEqual(self.employee.exit_progress, expected_exit_1)

        # Unlink the second exit document
        doc_exit_2.unlink()
        self.assertNotIn(
            self.exit_checklist_2, self.employee.exit_checklist_ids,
        )
        self.assertEqual(self.employee.exit_progress, 0.0)

    def test_progress_recomputes_when_checklist_count_changes(self):
        """Test progress automatically recomputes when checklists change."""
        total_entry = self.env['employee.checklist'].search_count(
            [('document_type', '=', 'entry')],
        )
        # Attach entry_checklist_1 to employee
        self.env['hr.employee.document'].create({
            'name': 'Entry Doc 1',
            'document_id': self.entry_checklist_1.id,
            'employee_id': self.employee.id,
        })
        self.assertEqual(
            self.employee.entry_progress,
            round(100.0 / total_entry, 2),
        )

        # Create a new entry checklist
        checklist_extra = self.env['employee.checklist'].create({
            'name': 'Extra Entry Checklist',
            'document_type': 'entry',
        })
        self.assertEqual(
            self.employee.entry_progress,
            round(100.0 / (total_entry + 1), 2),
        )

        # Change checklist_extra document_type to 'other'
        checklist_extra.write({'document_type': 'other'})
        self.assertEqual(
            self.employee.entry_progress,
            round(100.0 / total_entry, 2),
        )

        # Unlink checklist_extra
        checklist_extra.unlink()
        self.assertEqual(
            self.employee.entry_progress,
            round(100.0 / total_entry, 2),
        )

    def test_progress_zero_total_checklists(self):
        """Test progress is zero when no checklists exist without deleting records."""
        with patch.object(type(self.env['employee.checklist']), 'search_count', return_value=0):
            self.env.add_to_compute(self.employee._fields['entry_progress'], self.employee)
            self.env.add_to_compute(self.employee._fields['exit_progress'], self.employee)
            self.assertEqual(self.employee.entry_progress, 0.0)
            self.assertEqual(self.employee.exit_progress, 0.0)
