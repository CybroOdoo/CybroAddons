"""Storefront data used by Velox snippets and collection pages."""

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
#############################################################################
from datetime import date

from odoo import models
from odoo.fields import Domain
from odoo.http import request


class Website(models.Model):
    _inherit = 'website'

    def _velox_trending_template_ids(self, min_qty=5, limit=200):
        self.ensure_one()
        groups = self.env['sale.order.line'].sudo()._read_group(
            domain=[
                ('order_id.website_id', '=', self.id),
                ('order_id.state', 'in', ['sale', 'done']),
                ('order_id.date_order', '>=', date.today().replace(day=1)),
                ('product_id.active', '=', True),
            ],
            groupby=['product_id'],
            aggregates=['product_uom_qty:sum'],
            order='product_uom_qty:sum desc',
            limit=limit,
        )
        return list(dict.fromkeys(
            variant.product_tmpl_id.id for variant, quantity in groups
            if variant and quantity > min_qty
        ))

    def _velox_published_products_domain(self):
        return self.sale_product_domain() & Domain('is_published', '=', True)

    def _velox_ribbon_products(self, ribbon_xmlid):
        products = self.env['product.template']
        ribbon = self.env.ref(ribbon_xmlid, raise_if_not_found=False)
        if not ribbon:
            return products
        return products.search(
            self._velox_published_products_domain() & Domain('website_ribbon_id', '=', ribbon.id),
            order='create_date desc',
            limit=8,
        )

    def _velox_trending_products(self):
        products = self.env['product.template']
        domain = self._velox_published_products_domain()
        ranked_ids = self._velox_trending_template_ids(limit=64)
        visible = products.search(domain & Domain('id', 'in', ranked_ids))
        if visible:
            visible_ids = set(visible.ids)
            return products.browse([product_id for product_id in ranked_ids if product_id in visible_ids][:8])
        return products.search(domain, order='create_date desc', limit=8)

    def _velox_related_products(self, product):
        products = self.env['product.template']
        domain = self._velox_published_products_domain() & Domain('id', '!=', product.id)
        accessory_ids = product.sudo().accessory_product_ids.product_tmpl_id.ids
        accessories = products.search(domain & Domain('id', 'in', accessory_ids))
        if accessories:
            return products.browse([product_id for product_id in accessory_ids if product_id in accessories.ids][:4])
        return products.search(domain & Domain('categ_id', '=', product.categ_id.id), limit=4)

    def _velox_sport_categories(self):
        return self.env['product.public.category'].search(
            self.website_domain() & Domain('parent_id', '=', False),
            limit=5,
        )

    def _velox_wishlisted_templates(self):
        if request and request.is_frontend:
            return self.env['product.wishlist'].current().product_id.product_tmpl_id
        return self.env['product.template']
