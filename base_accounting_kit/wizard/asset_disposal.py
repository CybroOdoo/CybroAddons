# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
from odoo import api, fields, models, _


class AssetDispose(models.TransientModel):
    """Wizard to sell or scrap an asset, or a share of it, booking the
    gain/loss; a sale can come from a customer invoice."""
    _name = 'asset.dispose'
    _description = 'Sell or Dispose Asset'

    asset_id = fields.Many2one('account.asset.asset', string='Asset',
                               required=True)
    currency_id = fields.Many2one(related='asset_id.currency_id')
    disposal_type = fields.Selection(
        [('scrap', 'Scrap'), ('sale', 'Sale')],
        string='Disposal Type', required=True, default='scrap')
    date = fields.Date(string='Disposal Date', required=True,
                       default=fields.Date.context_today)
    disposal_percent = fields.Float(
        string="Disposed (%)", default=100.0, digits=(5, 2),
        help="Share of the asset sold or scrapped; the rest keeps depreciating.")
    sale_line_id = fields.Many2one(
        'account.move.line', string="Sale Invoice Line",
        domain="[('move_id.move_type', '=', 'out_invoice'), ('parent_state', '=', 'posted'), "
               "('display_type', '=', 'product'), ('company_id', '=', company_id)]",
        help="The customer invoice line of the sale: its amount is the sale value "
             "and its account is cleared by the disposal entry.")
    company_id = fields.Many2one(related='asset_id.company_id')
    sale_value = fields.Monetary(string='Sale Value',
                                 help="Proceeds received from the sale.")
    sale_account_id = fields.Many2one(
        'account.account', string='Proceeds Account',
        help="Account debited with the sale proceeds (e.g. a bank or "
             "receivable account).")

    @api.onchange('sale_line_id')
    def _onchange_sale_line_id(self):
        if self.sale_line_id:
            self.sale_value = -self.sale_line_id.balance
            self.sale_account_id = self.sale_line_id.account_id

    def action_dispose(self):
        self.ensure_one()
        sale = self.disposal_type == 'sale'
        move = self.asset_id._dispose(
            self.date, sale_value=self.sale_value if sale else 0.0,
            sale_account=self.sale_account_id if sale else False,
            percent=self.disposal_percent,
            sale_invoice=self.sale_line_id.move_id if sale and self.sale_line_id else None)
        return {
            'name': _('Disposal Entry'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': move.id,
            'target': 'current',
        }
