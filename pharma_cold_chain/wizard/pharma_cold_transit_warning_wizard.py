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
from odoo import fields, models

from ..models.cold_chain_tools import skip_transit_warning


class PharmaColdTransitWarningWizard(models.TransientModel):
    """Displays transit temperature analysis warnings before delivery validation."""
    _name = 'pharma.cold.transit.warning.wizard'
    _description = 'Cold Chain Transit Validation Warning'

    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Transfer',
        required=True,
        readonly=True,
    )
    warning_message = fields.Text(
        string='Analysis Summary',
        readonly=True,
    )
    action_method = fields.Char(
        default='button_validate',
        readonly=True,
    )

    def action_confirm_validate(self):
        """Proceed with the interrupted action after acknowledging the cold chain analysis warnings."""
        self.ensure_one()
        self.picking_id.message_post(body=self.env._(
            "Cold Chain Transit Analysis Warning acknowledged by %(user)s:\n%(msg)s",
            user=self.env.user.name,
            msg=self.warning_message,
        ))
        method = self.action_method if self.action_method in ('button_validate', 'action_put_in_pack') else 'button_validate'
        with skip_transit_warning():
            return getattr(self.picking_id, method)()

