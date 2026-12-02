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
from datetime import datetime

import pytz

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class IrSequence(models.Model):
    """inherit ir.sequence to add fields and methods"""
    _inherit = "ir.sequence"

    @api.constrains('number_increment')
    def _check_journal_number_increment(self):
        """A sequence used by a journal must always move forward."""
        invalid = self.filtered(lambda seq: seq.number_increment < 1)
        if invalid and self.env['account.journal'].sudo().search_count(
                [('sequence_id', 'in', invalid.ids)]):
            raise ValidationError(_(
                "The step of a sequence used by a journal must be at least "
                "1."))

    def _get_prefix_suffix(self, date=None, date_range=None):
        """Return interpolated prefix/suffix with extra month text tokens."""

        def _interpolate(string, values):
            return (string % values) if string else ''

        def _interpolation_dict():
            now = range_date = effective_date = datetime.now(
                pytz.timezone(self.env.context.get('tz') or 'UTC'))
            if date or self.env.context.get('ir_sequence_date'):
                effective_date = fields.Datetime.from_string(
                    date or self.env.context.get('ir_sequence_date'))
            if date_range or self.env.context.get('ir_sequence_date_range'):
                range_date = fields.Datetime.from_string(
                    date_range or self.env.context.get('ir_sequence_date_range'))

            sequences = {
                'year': '%Y', 'month': '%m', 'month_name': '%B',
                'month_abbr': '%b', 'day': '%d', 'y': '%y', 'doy': '%j',
                'woy': '%W', 'weekday': '%w', 'h24': '%H', 'h12': '%I',
                'min': '%M', 'sec': '%S',
            }
            values = {}
            for key, date_format in sequences.items():
                values[key] = effective_date.strftime(date_format)
                values['range_' + key] = range_date.strftime(date_format)
                values['current_' + key] = now.strftime(date_format)
            return values

        self.ensure_one()
        values = _interpolation_dict()
        try:
            interpolated_prefix = _interpolate(self.prefix, values)
            interpolated_suffix = _interpolate(self.suffix, values)
        except (KeyError, ValueError, TypeError):
            raise UserError(_('Invalid prefix or suffix for sequence "%s"',
                              self.name))
        return interpolated_prefix, interpolated_suffix
