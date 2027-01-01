# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class AgricultureShortCodeMixin(models.AbstractModel):
    """Short code of 1-3 letters/digits. Concrete models must define ``name`` and ``company_id`` and
    add their own ``UNIQUE(short_code, company_id)`` constraint."""
    _name = 'agriculture.short.code.mixin'
    _description = 'Short Code Mixin'

    short_code = fields.Char(
        required=True, copy=False,
        help='1 to 3 letters or digits, unique in the company. Suggested from the name; you can change it.')

    @api.model
    def _used_short_codes(self, company_id):
        records = self.sudo().with_context(active_test=False).search_fetch(
            [('company_id', '=', company_id)], ['short_code'])
        return set(records.mapped('short_code'))

    @api.model
    def _suggest_short_code(self, name, used):
        base = re.sub(r'[^A-Za-z0-9]', '', name or '').upper() or 'X'
        candidate = base[:3]
        counter = 0
        while candidate in used:
            counter += 1
            suffix = str(counter)
            if len(suffix) > 3:
                raise UserError(self.env._("No free short code is left for %s.", name))
            candidate = base[:3 - len(suffix)] + suffix
        return candidate

    @api.onchange('name')
    def _onchange_name_suggest_short_code(self):
        if self.name and not self.short_code:
            used = self._used_short_codes(self.company_id.id or self.env.company.id)
            self.short_code = self._suggest_short_code(self.name, used)

    @api.constrains('short_code')
    def _check_short_code_format(self):
        for record in self:
            if not re.fullmatch(r'[A-Z0-9]{1,3}', record.short_code or ''):
                raise ValidationError(self.env._("The short code must be 1 to 3 letters or digits."))

    @api.model_create_multi
    def create(self, vals_list):
        taken = {}
        for vals in vals_list:
            code = (vals.get('short_code') or '').strip().upper()
            if not code:
                company_id = vals.get('company_id') or self.env.company.id
                if company_id not in taken:
                    taken[company_id] = self._used_short_codes(company_id)
                code = self._suggest_short_code(vals.get('name'), taken[company_id])
                taken[company_id].add(code)
            vals['short_code'] = code
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('short_code'):
            vals['short_code'] = vals['short_code'].strip().upper()
        return super().write(vals)
