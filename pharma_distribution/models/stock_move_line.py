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
from odoo import api, fields, models


class StockMoveLine(models.Model):
    """Exposes batch number, manufacturing date, and expiry date on stock move lines."""
    _inherit = 'stock.move.line'

    lot_manufacture_date = fields.Date(
        string='Manufacturing Date',
        compute='_compute_pharma_lot_dates',
        store=True,
        readonly=True,
        help='Manufacturing date of the allocated product batch/lot.'
    )
    lot_expiry_date = fields.Date(
        string='Expiry Date',
        compute='_compute_pharma_lot_dates',
        store=True,
        readonly=True,
        help='Expiry date of the allocated product batch/lot.'
    )

    @api.depends('lot_id', 'lot_id.manufacture_date', 'lot_id.expiration_date')
    def _compute_pharma_lot_dates(self):
        for line in self:
            lot = line.lot_id
            if lot:
                line.lot_manufacture_date = lot.manufacture_date or False
                exp = lot.expiration_date
                line.lot_expiry_date = exp.date() if exp and hasattr(exp, 'date') else (exp or False)
            else:
                line.lot_manufacture_date = False
                line.lot_expiry_date = False

