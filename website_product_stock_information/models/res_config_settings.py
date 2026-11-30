# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """To add fields for selecting location and stock type for stock details
    in website"""
    _inherit = 'res.config.settings'

    location_type = fields.Selection(selection=[('all', 'All'),
                                                ('specific', 'Specific')],
                                     help="Choose stock for a specific location"
                                          " or all locations.")
    stock_location_id = fields.Many2one('stock.location',
                                        string='Stock Location',
                                        help='Choose a specific location')
    stock_type = fields.Selection(selection=[('on_hand', 'On Hand Quantity'),
                                             ('forecast', 'Forecasted Quantity')
                                             ], help='Choose stock type')

    def set_values(self):
        """to set values as default values of product when creating."""
        super().set_values()
        default_location = self.env.ref('stock.stock_location_stock', raise_if_not_found=False)
        default_location_id = default_location.id if default_location else False
        IrDefault = self.env['ir.default'].sudo()
        IrDefault.set('product.template', 'location_type',
                      self.location_type)
        IrDefault.set('product.template', 'stock_location_id',
                      self.stock_location_id.id or default_location_id)
        IrDefault.set('product.template', 'stock_type',
                      self.stock_type)

    @api.model
    def get_values(self):
        """to get values in settings"""
        res = super().get_values()
        default_location = self.env.ref('stock.stock_location_stock', raise_if_not_found=False)
        default_location_id = default_location.id if default_location else False
        IrDefaultGet = self.env['ir.default'].sudo()._get
        res.update(
            location_type=IrDefaultGet('product.template', 'location_type') or
                          'all',
            stock_location_id=IrDefaultGet('product.template',
                                           'stock_location_id') or
                              default_location_id,
            stock_type=IrDefaultGet('product.template', 'stock_type') or
                       'on_hand')
        return res
