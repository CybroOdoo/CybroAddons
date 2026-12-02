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
from datetime import date

from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestAccountMove(TransactionCase):
    """Test account move names with journal sequence month tokens."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sequence = cls.env['ir.sequence'].create({
            'name': 'Test Move Character Month Sequence',
            'code': 'test.move.character.month.sequence',
            'prefix': 'INV/%(month_name)s',
            'suffix': '%(month_abbr)s',
            'number_increment': 1,
        })
        cls.journal = cls.env['account.journal'].create({
            'name': 'Test Move Character Month Journal',
            'code': 'TMM',
            'type': 'sale',
            'is_custom_sequence': True,
            'sequence_id': cls.sequence.id,
        })

    def test_starting_sequence_uses_character_month_tokens(self):
        """Fallback starting sequence uses interpolated prefix and suffix."""
        move_date = date(2026, 5, 19)
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': move_date,
        })

        self.assertEqual(
            move._get_starting_sequence(),
            'INV/%s/2026/1%s' % (
                move_date.strftime('%B'),
                move_date.strftime('%b'),
            ),
            "Starting sequence should include character month values."
        )

    def test_next_sequence_uses_move_date_for_character_month_tokens(self):
        """Generated move name uses the account move date for month tokens."""
        move_date = date(2026, 5, 19)
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': move_date,
        })

        move._set_next_sequence()

        self.assertEqual(
            move.name,
            'INV/%s/2026/1/%s' % (
                move_date.strftime('%B'),
                move_date.strftime('%b'),
            ),
            "Move name should use month name and abbreviation tokens."
        )

    def test_edit_sequence_after_posting(self):
        """Editing the sequence after an entry is created/posted updates the next entry."""
        move_date = date(2026, 6, 10)
        first_move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': move_date,
        })
        first_move._set_next_sequence()
        self.sequence.write({'prefix': 'NEW', 'suffix': 'END'})
        second_move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': move_date,
        })
        second_move._set_next_sequence()
        self.assertEqual(
            second_move.name,
            'NEW/2026/2/END',
            "Next move should reflect updated sequence prefix and suffix."
        )

    def test_purchase_journal_starting_sequence(self):
        """Purchase journal starting sequence uses custom sequence prefix/suffix."""
        purchase_seq = self.env['ir.sequence'].create({
            'name': 'Purchase Sequence',
            'prefix': 'BILL',
            'suffix': 'P',
            'number_increment': 1,
            'number_next_actual': 1,
        })
        purchase_journal = self.env['account.journal'].create({
            'name': 'Test Purchase Journal',
            'code': 'TPJ',
            'type': 'purchase',
            'is_custom_sequence': True,
            'sequence_id': purchase_seq.id,
        })
        move = self.env['account.move'].create({
            'journal_id': purchase_journal.id,
            'move_type': 'in_invoice',
            'date': date(2026, 7, 15),
        })
        self.assertEqual(
            move._get_starting_sequence(),
            'BILL/2026/1P',
            "Purchase journal starting sequence should use custom prefix and suffix."
        )

    def test_bank_journal_starting_sequence(self):
        """Bank journal starting sequence uses custom sequence prefix/suffix."""
        bank_seq = self.env['ir.sequence'].create({
            'name': 'Bank Sequence',
            'prefix': 'BNK',
            'suffix': 'B',
            'number_increment': 1,
            'number_next_actual': 1,
        })
        bank_journal = self.env['account.journal'].create({
            'name': 'Test Bank Journal',
            'code': 'TBK',
            'type': 'bank',
            'is_custom_sequence': True,
            'sequence_id': bank_seq.id,
        })
        move = self.env['account.move'].create({
            'journal_id': bank_journal.id,
            'move_type': 'entry',
            'date': date(2026, 8, 20),
        })
        self.assertEqual(
            move._get_starting_sequence(),
            'BNK/2026/1B',
            "Bank journal starting sequence should use custom prefix and suffix."
        )

    def test_step_size_matches_sequence_next_number(self):
        """Journal step_size reflects sequence number_next_actual and sets starting number."""
        self.sequence.number_next_actual = 5
        self.assertEqual(
            self.journal.step_size,
            5,
            "step_size should reflect updated sequence number_next_actual."
        )
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': date(2026, 9, 1),
        })
        self.assertIn(
            '/2026/5',
            move._get_starting_sequence(),
            "Starting sequence should use step_size as the initial number."
        )

    def test_first_entry_uses_next_number(self):
        """The first entry of a period gets the sequence's next number."""
        self.sequence.number_next_actual = 5
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': date(2026, 9, 1),
        })
        move._set_next_sequence()
        self.assertIn('/2026/5/', move.name)

    def test_non_custom_journal_keeps_standard_numbering(self):
        """A journal without Custom Sequence ignores our overrides."""
        self.journal.is_custom_sequence = False
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'move_type': 'out_invoice',
            'date': date(2026, 9, 1),
        })
        self.assertNotIn('INV', move._get_starting_sequence())
