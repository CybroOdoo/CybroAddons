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
from odoo import api, models


class PharmaRetentionWithdrawal(models.Model):
    """Provide a human-readable display_name for retention sample withdrawals."""
    _inherit = 'pharma.retention.withdrawal'

    @api.depends('sample_id.name', 'reference', 'date')
    def _compute_display_name(self):
        """Format withdrawal display name using sample name and reference/date."""
        for rec in self:
            sample_name = rec.sample_id.name or self.env._('Sample')
            suffix = rec.reference or (str(rec.date) if rec.date else '')
            rec.display_name = f"{sample_name} ({suffix})" if suffix else sample_name

