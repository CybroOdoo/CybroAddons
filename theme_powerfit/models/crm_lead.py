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
"""Extension of crm.lead to clean up the gym plan enquiry description."""

import html

from odoo import api, models


class CrmLead(models.Model):
    """Unescape the website form description of a gym plan enquiry."""

    _inherit = 'crm.lead'

    @api.model
    def _unescape_gym_plan_description(self, description):
        """Return the description with its HTML restored when it holds a gym plan enquiry.

        The website form escapes the description with ``plaintext2html`` and, when
        custom fields are present, escapes it again with ``nl2br_enclose``. The text
        is unescaped until the original HTML is back.
        """
        if description and 'Selected Gym Plan' in description:
            for _ in range(3):
                if '&lt;' in description or '&amp;' in description:
                    description = html.unescape(description)
        return description

    @api.model_create_multi
    def create(self, vals_list):
        """Unescape the description of gym plan enquiries on creation."""
        for vals in vals_list:
            if 'description' in vals:
                vals['description'] = self._unescape_gym_plan_description(vals['description'])
        return super().create(vals_list)

    def write(self, vals):
        """Unescape the description of gym plan enquiries on update."""
        if 'description' in vals:
            vals['description'] = self._unescape_gym_plan_description(vals['description'])
        return super().write(vals)
