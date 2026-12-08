#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author:Abhijith CK(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestEmployeeChecklist(TransactionCase):
    """Test suite for Employee Checklist functionality."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        # Clean existing checklists to ensure isolated test environment
        cls.env['employee.checklist'].search([]).unlink()

        # Create two entry checklists and two exit checklists
        cls.entry_checklist_1 = cls.env['employee.checklist'].create({
            'name': 'Entry Checklist 1',
            'document_type': 'entry',
        })
        cls.entry_checklist_2 = cls.env['employee.checklist'].create({
            'name': 'Entry Checklist 2',
            'document_type': 'entry',
        })
        cls.exit_checklist_1 = cls.env['employee.checklist'].create({
            'name': 'Exit Checklist 1',
            'document_type': 'exit',
        })
        cls.exit_checklist_2 = cls.env['employee.checklist'].create({
            'name': 'Exit Checklist 2',
            'document_type': 'exit',
        })

        # Create Employee
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Employee',
        })

    def test_entry_exit_progress_and_unlink(self):
        """Test document attachment, progress updates, and partial unlinking."""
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
        self.assertEqual(self.employee.entry_progress, 50.0)

        # Create second entry document
        doc_entry_2 = self.env['hr.employee.document'].create({
            'name': 'Entry Doc 2',
            'document_id': self.entry_checklist_2.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.entry_checklist_2, self.employee.entry_checklist_ids)
        self.assertEqual(self.employee.entry_progress, 100.0)

        # Unlink only the first entry document: entry_checklist_2 must remain!
        doc_entry_1.unlink()
        self.assertNotIn(
            self.entry_checklist_1, self.employee.entry_checklist_ids,
        )
        self.assertIn(
            self.entry_checklist_2, self.employee.entry_checklist_ids,
        )
        self.assertEqual(self.employee.entry_progress, 50.0)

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
        self.assertEqual(self.employee.exit_progress, 50.0)

        doc_exit_2 = self.env['hr.employee.document'].create({
            'name': 'Exit Doc 2',
            'document_id': self.exit_checklist_2.id,
            'employee_id': self.employee.id,
        })
        self.assertIn(self.exit_checklist_2, self.employee.exit_checklist_ids)
        self.assertEqual(self.employee.exit_progress, 100.0)

        # Unlink only the first exit document: exit_checklist_2 must remain!
        doc_exit_1.unlink()
        self.assertNotIn(
            self.exit_checklist_1, self.employee.exit_checklist_ids,
        )
        self.assertIn(
            self.exit_checklist_2, self.employee.exit_checklist_ids,
        )
        self.assertEqual(self.employee.exit_progress, 50.0)

        # Unlink the second exit document
        doc_exit_2.unlink()
        self.assertNotIn(
            self.exit_checklist_2, self.employee.exit_checklist_ids,
        )
        self.assertEqual(self.employee.exit_progress, 0.0)

    def test_progress_recomputes_when_checklist_count_changes(self):
        """Test progress automatically recomputes when checklists change."""
        # Attach entry_checklist_1 to employee (1 out of 2 = 50%)
        self.env['hr.employee.document'].create({
            'name': 'Entry Doc 1',
            'document_id': self.entry_checklist_1.id,
            'employee_id': self.employee.id,
        })
        self.assertEqual(self.employee.entry_progress, 50.0)

        # Create a 3rd entry checklist: progress should become 1/3 = 33.33%
        checklist_3 = self.env['employee.checklist'].create({
            'name': 'Entry Checklist 3',
            'document_type': 'entry',
        })
        self.assertEqual(self.employee.entry_progress, 33.33)

        # Change checklist_3 document_type to 'other': total entry becomes 2 again (50%)
        checklist_3.write({'document_type': 'other'})
        self.assertEqual(self.employee.entry_progress, 50.0)

        # Unlink checklist_2: total entry becomes 1, so 1/1 = 100%
        self.entry_checklist_2.unlink()
        self.assertEqual(self.employee.entry_progress, 100.0)
