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
from lxml import etree
from markupsafe import Markup

from odoo import api, fields, models
from odoo.http import request


class Website(models.Model):
    """ Inherited and added the shop product layout field"""
    _inherit = 'website'

    shop_product_layout = fields.Selection(
        selection=[('list', 'List'), ('grid', 'Grid')],
        default='grid',
    )

    @api.model
    def _get_target_website(self):
        """Return the current website from the active request or environment."""
        env = self.env
        website = (
            env.website
            or (request and getattr(request, 'website', False))
            or env['website'].browse(env.context.get('host_id'))
            or env.ref('website.default_website', raise_if_not_found=False)
            or env['website'].search([], limit=1)
        )
        return website

    @api.model
    def set_shop_product_layout(self, layout):
        """Set the shop product layout classes and gap for the current website."""
        website = self._get_target_website()
        if layout == 'list':
            write_vals = {
                'shop_opt_products_design_classes': 'o_wsale_products_opt_name_color_regular o_wsale_products_opt_thumb_cover o_wsale_products_opt_has_cta o_wsale_products_opt_has_wishlist o_wsale_products_opt_actions_inline o_wsale_products_opt_cc o_wsale_products_opt_cc1 o_wsale_products_opt_rounded_1 o_wsale_products_opt_actions_promote o_wsale_products_opt_name_size_body o_wsale_products_opt_layout_list o_wsale_products_opt_design_condensed',
                'shop_gap': '4px',
            }
        else:
            write_vals = {
                'shop_opt_products_design_classes': 'o_wsale_products_opt_name_color_regular o_wsale_products_opt_thumb_cover o_wsale_products_opt_img_secondary_show o_wsale_products_opt_img_hover_zoom_out_light o_wsale_products_opt_has_cta o_wsale_products_opt_has_wishlist o_wsale_products_opt_has_comparison o_wsale_products_opt_actions_onhover o_wsale_products_opt_wishlist_fixed o_wsale_products_opt_actions_subtle o_wsale_products_opt_thumb_4_3 o_wsale_products_opt_layout_catalog o_wsale_products_opt_design_grid',
                'shop_gap': '0px',
            }
            layout = 'grid'
        write_vals['shop_product_layout'] = layout
        website.write(write_vals)
        return True

    @api.model
    def get_shop_product_layout(self):
        """Return the configured shop product layout for the current website."""
        website = self._get_target_website()
        return website.sudo().shop_product_layout or 'grid'

    @api.model
    def _has_theme_about_us_snippet(self):
        """Check whether the theme About Us snippet view is active on the current website."""
        website = self or self._get_target_website()
        return bool(self.env['ir.ui.view'].sudo().search([
            ('key', '=', 'theme_electronest.snippet_about_us'),
            ('website_id', 'in', [False, website.id]),
        ], limit=1))

    @api.model
    def get_best_offers_products(self, limit=10):
        """Return promoted website products prioritizing discounted offers."""
        website = self or self._get_target_website()
        domain = website.sale_product_domain()
        ProductTemplate = self.env['product.template']
        candidates = ProductTemplate.search(
            domain,
            order='website_sequence asc, id desc',
            limit=max(limit * 3, 30),
        )
        discounted = candidates.filtered(
            lambda p: p.compare_list_price and p.compare_list_price > p.list_price
        )
        ordered = discounted + (candidates - discounted)
        return ordered[:limit]

    @api.model
    def get_recently_viewed_products(self, current_product_id=False, limit=10):
        """Return visitor-tracked recently viewed products with catalog fallback."""
        website = self or self._get_target_website()
        domain = list(website.sale_product_domain())
        if current_product_id:
            domain.append(('id', '!=', current_product_id))

        ProductTemplate = self.env['product.template']
        tracked_templates = ProductTemplate
        visitor = self.env['ir.http']._get_visitor_from_request()
        if visitor:
            tracks = self.env['website.track'].sudo().search(
                [('visitor_id', '=', visitor.id), ('product_id', '!=', False)],
                order='visit_datetime desc',
                limit=limit * 3,
            )
            tracked_ids = []
            for track in tracks:
                tmpl_id = track.product_id.product_tmpl_id.id
                if tmpl_id and tmpl_id != current_product_id and tmpl_id not in tracked_ids:
                    tracked_ids.append(tmpl_id)
            if tracked_ids:
                valid_tracked = ProductTemplate.search(
                    domain + [('id', 'in', tracked_ids)]
                )
                valid_by_id = {p.id: p for p in valid_tracked}
                for tid in tracked_ids:
                    if tid in valid_by_id:
                        tracked_templates |= valid_by_id[tid]
                tracked_templates = tracked_templates[:limit]

        remaining = limit - len(tracked_templates)
        if remaining > 0:
            fallback_domain = domain + [('id', 'not in', tracked_templates.ids)]
            tracked_templates |= ProductTemplate.search(
                fallback_domain,
                order='website_sequence asc, id desc',
                limit=remaining,
            )
        return tracked_templates

    @api.model
    def _get_theme_about_us_html(self):
        """Return About Us snippet HTML when the theme is not active on the website."""
        theme_view = self.env['theme.ir.ui.view'].sudo().search([
            ('key', '=', 'theme_electronest.snippet_about_us'),
        ], limit=1)
        if not theme_view or not theme_view.arch:
            return ''
        root = etree.fromstring(theme_view.arch.encode('utf-8'))
        inner = ''.join(etree.tostring(child, encoding='unicode') for child in root)
        return Markup(inner)
