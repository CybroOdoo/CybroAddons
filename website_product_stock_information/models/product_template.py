# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Aleena K (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
from odoo import fields, models


class ProductTemplate(models.Model):
    """To inherit location and stock selection fields to product template"""
    _inherit = 'product.template'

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

    def _get_combination_info(self, combination=False, product_id=False,
                              add_qty=1, parent_combination=False,
                              only_template=False):
        """To add stock details and calculate stock details for product page."""
        combination_info = super()._get_combination_info(
            combination=combination,
            product_id=product_id,
            add_qty=add_qty,
            parent_combination=parent_combination,
            only_template=only_template,
        )
        prod_id = combination_info.get('product_id')
        if prod_id:
            product = self.env['product.product'].sudo().browse(prod_id)
            if self.location_type == 'specific' and self.stock_location_id:
                product = product.with_context(location=self.stock_location_id.id)
            free_qty = (
                product.virtual_available
                if self.stock_type == 'forecast'
                else product.qty_available
            )
        else:
            template = self.sudo()
            if self.location_type == 'specific' and self.stock_location_id:
                template = template.with_context(location=self.stock_location_id.id)
            free_qty = (
                template.virtual_available
                if self.stock_type == 'forecast'
                else template.qty_available
            )
        combination_info['free_qty'] = free_qty
        combination_info['stock'] = (
            'in_stock' if free_qty and free_qty > 0 else 'out_of_stock'
        )
        return combination_info
