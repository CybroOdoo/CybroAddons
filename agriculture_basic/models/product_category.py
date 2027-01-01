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

# code: (name, agriculture types of its products)
FARM_CATEGORIES = {
    'inputs': ('Farm Inputs', ('seed', 'fertilizer', 'pesticide', 'feed', 'medicine')),
    'produce': ('Farm Produce', ('produce',)),
}


class ProductCategory(models.Model):
    _inherit = 'product.category'

    agri_farm_code = fields.Char(
        'Farm Category', copy=False, index='btree_not_null',
        help='Set on the product categories created for the farm (inputs and produce). Their products are kept at '
             'average cost, so what a crop cycle or batch uses up costs what was paid for it.')

    @api.model
    def _agri_get_farm_category(self, agri_type):
        """The farm category of an agriculture type (empty when it has none), created the first time."""
        for code, (name, types) in FARM_CATEGORIES.items():
            if agri_type in types:
                category = self.sudo().search([('agri_farm_code', '=', code)], limit=1)
                if not category:
                    category = self.sudo().create({
                        'name': name,
                        'agri_farm_code': code,
                    })
                    category._agri_use_average_cost(
                        self.env['res.company'].sudo().search([('active', '=', True)]))
                return category
        return self.browse()

    def _agri_use_average_cost(self, companies):
        for company in companies:
            self.with_company(company).property_cost_method = 'average'
