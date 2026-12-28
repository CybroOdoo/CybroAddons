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


class StockMove(models.Model):
    """Carry textile fabric attributes and transporter onto stock moves."""

    _inherit = 'stock.move'

    textile_shade = fields.Char(related='sale_line_id.textile_shade', string='Shade')
    textile_gsm = fields.Float(related='sale_line_id.textile_gsm', string='GSM')
    textile_width = fields.Float(related='sale_line_id.textile_width', string='Width (in)')

    def _get_new_picking_values(self):
        """Carry the order's transporter to every delivery created for it."""
        vals = super()._get_new_picking_values()
        if self.picking_type_id.code == 'outgoing':
            transporter = self.sale_line_id.order_id.transporter_id
            if len(transporter) == 1:
                vals['transporter_id'] = transporter.id
        return vals
