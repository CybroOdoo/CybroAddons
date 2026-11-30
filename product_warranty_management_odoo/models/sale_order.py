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
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models


class SaleOrder(models.Model):
    """
    Inherit sale.order to integrate warranty checks into the sales process.
    Automatically identifies products with warranties upon order confirmation.
    """
    _inherit = 'sale.order'

    is_warranty_check = fields.Boolean(
        string='Warranty Check',
        help='Indicates if any product in the sale order has an active warranty.')

    def action_confirm(self):
        """
        Overrides the default action_confirm to check for products with
        available warranties in the order lines.
        """
        res = super().action_confirm()
        for order in self:
            if order.order_line.filtered(
                    lambda x: x.product_id.is_warranty_available):
                order.is_warranty_check = True
            else:
                order.is_warranty_check = False
        return res

    def action_open_smart_tab(self):
        """
        Opens a window displaying warranty details for products in the order.
        Uses product_template_action and its dedicated views.
        """
        domain = [
            ('id', 'in',
             self.order_line.mapped('product_id.product_tmpl_id.id')),
            ('is_warranty_available', '=', True),
        ]
        action = self.env['ir.actions.act_window']._for_xml_id(
            'product_warranty_management_odoo.product_template_action'
        )
        action['domain'] = domain
        return action
