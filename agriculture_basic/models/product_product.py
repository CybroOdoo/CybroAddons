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
from collections import defaultdict

from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    agri_on_hand = fields.Float(
        string='On Hand on the Farms', compute='_compute_agri_on_hand', digits='Product Unit',
        help='Farm Managers see the stock of the whole company, the other users that of the farms assigned to them.')

    @api.depends_context('uid', 'company')
    def _compute_agri_on_hand(self):
        domain = [
            ('product_id', 'in', self.ids), ('company_id', '=', self.env.company.id),
            ('location_id.usage', '=', 'internal'),
        ]
        if not self.env.user.has_group('agriculture_basic.group_agri_manager'):
            farms = self.env['agriculture.farm'].search([('company_id', '=', self.env.company.id)])
            domain.append(('location_id', 'child_of', farms.sudo().warehouse_id.view_location_id.ids))
        # sudo: farm users have no inventory rights, the locations are limited to their own farms
        found = defaultdict(float, {
            product.id: quantity for product, quantity
            in self.env['stock.quant'].sudo()._read_group(domain, ['product_id'], ['quantity:sum'])})
        for product in self:
            product.agri_on_hand = found[product.id]
