# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_popular = fields.Boolean(
        string='Is Popular', default=False,
        help='This product is popular'
    )
    popular_product_count = fields.Integer(
        string="Displayed Product Count",
        compute='_compute_popular_product_count',
        store=True,
        help='Count of published variants for this product'
    )

    @api.depends('product_variant_ids', 'product_variant_ids.website_published', 'product_variant_ids.active')
    def _compute_popular_product_count(self):
        """This function is used for counting the number of published variants for this product"""
        for product in self:
            product.popular_product_count = len(product.product_variant_ids.filtered(
                lambda v: v.website_published and v.active
            ))
