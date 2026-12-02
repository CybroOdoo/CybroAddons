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
from odoo import api, fields, models


class ProductTemplate(models.Model):
    """Inherit product.template to fetch published products and categories
    for the website snippet."""
    _inherit = 'product.template'

    category_id = fields.Char(
        string='Parent Category ID',
        compute="_compute_category_id",
        help="Stores the ID of the parent category of the product's category."
    )

    @api.depends('categ_id.parent_id')
    def _compute_category_id(self):
        """Get the parent category of the product."""
        for record in self:
            parent = record.categ_id.parent_id
            record.category_id = str(parent.id) if parent else ''

    @api.model
    def search_products(self, qry):
        """Search published products by name and return formatted data."""
        qry = (qry or '').strip()
        if not qry:
            return []
        domain = [
            ('is_published', '=', True),
            ('sale_ok', '=', True),
            ('name', 'ilike', qry),
        ]
        products = self.env['product.template'].search(domain)
        return [[
            product.name,
            product.id,
            product.list_price,
            f'/web/image/product.template/{product.id}/image_512/',
            product.currency_id.symbol,
        ] for product in products]

    @api.model
    def product_category(self, qry):
        """Search product categories matching query and return info."""
        qry = (qry or '').strip()
        if not qry:
            return []
        excluded = []
        for xmlid in [
            'product.product_category_goods',
            'product.product_category_services',
            'product.product_category_expenses',
        ]:
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                excluded.append(rec.id)

        categories = self.env['product.category'].search([
            ('id', 'not in', excluded),
            ('name', 'ilike', qry),
        ])
        return [[
            category.name,
            category.id,
            category.parent_id.name,
            category.parent_id.id,
            category.product_count,
        ] for category in categories]

    @api.model
    def search_all_categories(self):
        """Search all published products."""
        domain = [
            ('is_published', '=', True),
            ('sale_ok', '=', True),
        ]
        products = self.env['product.template'].search(domain)
        return [[
            product.name,
            product.id,
            product.list_price,
            f'/web/image/product.template/{product.id}/image_512/',
            product.currency_id.symbol,
        ] for product in products]

    @api.model
    def product_all_categories(self):
        """Search all product categories except base ones."""
        exclude_xmlids = [
            'product.product_category_goods',
            'product.product_category_services',
            'product.product_category_expenses',
        ]

        excluded_ids = []
        for xmlid in exclude_xmlids:
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                excluded_ids.append(rec.id)

        categories = self.env['product.category'].search([
            ('id', 'not in', excluded_ids),
        ])
        return [[
            category.name,
            category.id,
            category.parent_id.name,
            category.parent_id.id,
            category.product_count,
        ] for category in categories]
