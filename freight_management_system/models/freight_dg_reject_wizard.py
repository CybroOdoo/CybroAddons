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

from .dg_approval_stock_move import check_reviewer


class FreightDgRejectWizard(models.TransientModel):
    """The reason of a rejection of dangerous goods."""
    _name = 'freight.dg.reject.wizard'
    _description = "Reject Dangerous Goods"

    move_ids = fields.Many2many('stock.move', string="Dangerous Lines", required=True)
    note = fields.Text(string="Why are the goods rejected?", required=True,
                       help="The salesperson sees this and corrects the cargo.")

    def _open(self, moves):
        check_reviewer(self.env)
        lines = moves.filtered(lambda m: m.freight_cargo_type == 'dangerous' and m.freight_dg_state != 'not_required')
        if not lines:
            raise UserError(_("There is no dangerous line to reject."))
        # no record yet: the reason is required, so the wizard is created when the user submits it
        return {
            'type': 'ir.actions.act_window', 'name': _("Reject dangerous goods"), 'res_model': self._name,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'new',
            'context': {'default_move_ids': [(6, 0, lines.ids)]},
        }

    def action_reject(self):
        self.ensure_one()
        self.move_ids.action_freight_dg_reject(self.note)
        return {'type': 'ir.actions.act_window_close'}
