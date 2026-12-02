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
from odoo import api, fields, models


class ProductTemplate(models.Model):
    """Inherited product.template"""
    _inherit = 'product.template'

    is_age_restrict = fields.Boolean(
        string="Is Age Restricted",
        help="By enabling age restrictions on a product",
    )


class ProductProduct(models.Model):
    """Inherited product.product"""
    _inherit = 'product.product'

    is_age_restrict = fields.Boolean(
        related="product_tmpl_id.is_age_restrict",
        store=True,
        readonly=False,
    )

    @api.model
    def _load_pos_data_fields(self, config):
        """Extends the result of the _load_pos_data_fields method by appending
        the 'is_age_restrict' field."""
        if isinstance(config, int) and not isinstance(config, bool):
            config = self.env['pos.config'].browse(config)
        result = super()._load_pos_data_fields(config)
        if 'is_age_restrict' not in result:
            result.append('is_age_restrict')
        return result
