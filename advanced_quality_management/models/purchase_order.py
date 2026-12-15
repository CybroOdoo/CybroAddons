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
from odoo import models, fields, api


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    quality_fail_warning = fields.Char(
        string='Quality Failure Warning',
        compute='_compute_quality_fail_warning',
        store=False,
        help='A warning message displayed if the vendor has exceeded the configured '
             'quality check failure limit for any product in this order.'
    )

    @api.depends('partner_id', 'order_line.product_id')
    def _compute_quality_fail_warning(self):
        """
        Computes the warning message for quality failure limits. If a vendor has
        exceeded the maximum allowed failed checks for any ordered product, a warning
        is generated and stored on the purchase order.
        """
        # Retrieve the configured quality fail limit
        limit_str = self.env['ir.config_parameter'].sudo().get_str(
            'advanced_quality_management.quality_fail_limit', '0')
        try:
            fail_limit = int(limit_str)
        except ValueError:
            fail_limit = 0

        for order in self:
            if not order.partner_id or fail_limit <= 0:
                order.quality_fail_warning = False
                continue

            # Get unique products in the order lines
            products = order.order_line.mapped('product_id')
            if not products:
                order.quality_fail_warning = False
                continue

            warning_products = []
            for product in products:
                # Count the vendor's failed quality checks for this specific product
                failed_count = self.env['quality.check'].sudo().search_count([
                    ('picking_id.partner_id', '=', order.partner_id.id),
                    ('product_id', '=', product.id),
                    ('result', '=', 'fail')
                ])
                if failed_count >= fail_limit:
                    warning_products.append(f"{product.display_name} (Failed: {failed_count})")

            if warning_products:
                products_list = ", ".join(warning_products)
                order.quality_fail_warning = (
                    f"Warning: The vendor '{order.partner_id.name}' has exceeded the quality check "
                    f"failure limit (Limit: {fail_limit}) for the following product(s): {products_list}"
                )
            else:
                order.quality_fail_warning = False
