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
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestAccountJournal(TransactionCase):
    """Test journal sequence linkage."""

    def test_tokenized_prefix_is_not_copied_to_code(self):
        """A prefix with tokens must not overwrite the short code."""
        sequence = self.env['ir.sequence'].create({
            'name': 'Test Journal Character Month Sequence',
            'code': 'test.journal.character.month.sequence',
            'prefix': 'INV/%(month_name)s',
        })
        journal = self.env['account.journal'].new({
            'name': 'Test Character Month Journal',
            'code': 'TCM',
            'type': 'sale',
            'sequence_id': sequence,
        })

        journal._onchange_sequence_id()

        self.assertEqual(journal.code, 'TCM')
        self.assertEqual(sequence.prefix, 'INV/%(month_name)s')

    def test_editing_journal_code_never_changes_sequence_prefix(self):
        """The journal code and the shared sequence prefix are independent."""
        sequence = self.env['ir.sequence'].create({
            'name': 'Test Shared Sequence',
            'code': 'test.shared.sequence',
            'prefix': 'INV/%(year)s/',
        })
        journal = self.env['account.journal'].create({
            'name': 'Test Shared Journal',
            'code': 'TSJ',
            'type': 'sale',
            'is_custom_sequence': True,
            'sequence_id': sequence.id,
        })
        journal.code = 'TS2'
        self.assertEqual(sequence.prefix, 'INV/%(year)s/')

    def test_sequence_step_must_be_positive(self):
        """A journal sequence cannot have a step below 1."""
        sequence = self.env['ir.sequence'].create({
            'name': 'Test Step Sequence',
            'code': 'test.step.sequence',
            'prefix': 'STP',
        })
        self.env['account.journal'].create({
            'name': 'Test Step Journal',
            'code': 'TST',
            'type': 'sale',
            'is_custom_sequence': True,
            'sequence_id': sequence.id,
        })
        with self.assertRaises(ValidationError):
            sequence.number_increment = -1

    def test_journal_sequence_onchange_updates_code_for_short_prefix(self):
        """Simple sequence prefixes still update the journal short code."""
        sequence = self.env['ir.sequence'].create({
            'name': 'Test Journal Short Sequence',
            'code': 'test.journal.short.sequence',
            'prefix': 'BILL',
        })
        journal = self.env['account.journal'].new({
            'name': 'Test Short Prefix Journal',
            'code': 'TCJ',
            'type': 'sale',
            'sequence_id': sequence,
        })

        journal._onchange_sequence_id()

        self.assertEqual(
            journal.code,
            'BILL',
            "Journal code should still follow simple short sequence prefixes."
        )
