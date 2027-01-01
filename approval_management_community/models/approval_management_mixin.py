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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, models


class ApprovalManagementMixin(models.AbstractModel):
    """Keeps default values chosen by a client out of the fields people may not write."""
    _name = 'approval.management.mixin'
    _description = 'Protected Default Values'

    # fields that take default values from the context and from the user's own defaults
    _client_default_fields = frozenset()

    @api.model
    def default_get(self, fields):
        """The other fields only have the default value of their definition, also in sudo."""
        defaults = super().default_get([name for name in fields if name in self._client_default_fields])
        for name in set(fields) - self._client_default_fields:
            field = self._fields.get(name)
            if field and field.default:
                defaults[name] = field.convert_to_write(field.convert_to_cache(field.default(self), self), self)
        return defaults
