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
from odoo import fields, models
from odoo.exceptions import UserError


class PharmaReturnReasonWizard(models.TransientModel):
    """Wizard prompting for return type and reason before validating a return picking."""
    _name = 'pharma.return.reason.wizard'
    _description = 'Pharma Return Reason Wizard'

    picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        string='Return Transfers',
        required=True,
    )
    pharma_return_type = fields.Selection(
        selection=[
            ('damaged', 'Damaged in Transit'),
            ('near_expiry', 'Near Expiry / Expired'),
            ('complaint', 'Quality Complaint'),
            ('other', 'Other'),
        ],
        string='Return Type',
        required=True,
    )
    pharma_return_reason = fields.Text(
        string='Return Reason',
        required=True,
    )

    def action_confirm_and_validate(self):
        """Save return type/reason on the return pickings and continue validation."""
        self.ensure_one()
        if not (self.pharma_return_reason and self.pharma_return_reason.strip()):
            raise UserError(self.env._("Please enter a Return Reason before validating."))
        self.picking_ids.write({
            'pharma_return_type': self.pharma_return_type,
            'pharma_return_reason': self.pharma_return_reason.strip(),
        })
        return self.picking_ids.button_validate()

