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
from odoo import _, fields, models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    """inherit account.move to add methods"""
    _inherit = 'account.move'

    def _use_custom_journal_sequence(self):
        """Only journals that opted in and have a sequence use our numbering;
        every other journal keeps the standard Odoo behaviour."""
        self.ensure_one()
        journal = self.journal_id
        return bool(journal.is_custom_sequence and journal.sequence_id)

    def _get_starting_sequence(self):
        """Overriding the method, this method get the initial sequence of a
        journal"""
        self.ensure_one()
        if not self._use_custom_journal_sequence():
            return super()._get_starting_sequence()
        journal = self.journal_id
        interpolated_prefix, interpolated_suffix = journal.sequence_id.\
            _get_prefix_suffix(date=fields.Date.to_string(self.date))
        if interpolated_suffix:
            starting_sequence = "%s/%s/%s%s" % (
                interpolated_prefix, self.date.year, journal.step_size,
                interpolated_suffix)
        else:
            starting_sequence = "%s/%s/%04d" % (
                interpolated_prefix, self.date.year, journal.step_size)
        if journal.refund_sequence and self.move_type in (
                'out_refund', 'in_refund'):
            starting_sequence = "R" + starting_sequence
        if (journal.payment_sequence and self.origin_payment_id) or \
                self.env.context.get('is_payment'):
            starting_sequence = "P" + starting_sequence
        return starting_sequence

    def _set_next_sequence(self):
        """Overriding, to get the next sequence number"""
        self.ensure_one()
        if not self._use_custom_journal_sequence():
            return super()._set_next_sequence()
        journal = self.journal_id
        sequence = journal.sequence_id
        increment = sequence.number_increment
        if increment < 1:
            raise UserError(_(
                "The sequence of journal %s must have a step of at least 1.",
                journal.display_name))
        last_sequence = self._get_last_sequence()
        new = not last_sequence
        if new:
            last_sequence = self._get_last_sequence(relaxed=True) or \
                            self._get_starting_sequence()

        seq_format, format_values = self._get_sequence_format_param(
            last_sequence)
        interpolated_prefix, interpolated_suffix = sequence._get_prefix_suffix(
            date=fields.Date.to_string(self.date))
        if new:
            # the first entry of a period gets the configured next number
            format_values['seq'] = journal.step_size - increment
        format_values['seq'] += increment
        format_values['prefix1'] = interpolated_prefix + "/"
        format_values['suffix'] = (
            "/" + interpolated_suffix if interpolated_suffix else "")
        self[self._sequence_field] = seq_format.format(**format_values)
        self._compute_split_sequence()
