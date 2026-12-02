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
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    """inherit account.journal to add fields and methods"""
    _inherit = 'account.journal'

    sequence_id = fields.Many2one(
        'ir.sequence',
        string='Journal Entry Sequence',
        help='Select the sequence or create one.'
    )
    # Read-only on purpose: the sequence may be shared by several journals, so
    # the number is edited on the sequence itself, never from a journal.
    step_size = fields.Integer(
        related='sequence_id.number_next_actual',
        string='Next Number',
        readonly=True,
        help="Number given to the first entry of a period. Edit it on the "
             "sequence itself.")
    is_custom_sequence = fields.Boolean(default=False, string="Custom Sequence")

    @api.constrains('sequence_id')
    def _check_sequence_increment(self):
        for journal in self:
            if journal.sequence_id and journal.sequence_id.number_increment < 1:
                raise ValidationError(_(
                    "The sequence of journal %s must have a step of at least "
                    "1.", journal.display_name))

    @api.onchange('sequence_id')
    def _onchange_sequence_id(self):
        """Copy the sequence prefix to the short code, only when it fits.
        Prefixes with %(...)s tokens or longer than the code are skipped, as
        copying them would corrupt the code."""
        prefix = self.sequence_id.prefix
        if not prefix or '%' in prefix:
            return
        size = self._fields['code'].size
        if size and len(prefix) > size:
            return
        self.code = prefix

    @api.onchange('is_custom_sequence')
    def _onchange_is_custom_sequence(self):
        if not self.is_custom_sequence:
            self.sequence_id = False
