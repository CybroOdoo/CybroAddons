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
from odoo import fields, models


class ProductTemplate(models.Model):
    """Let a product be sold on quotation instead of through the cart."""
    _inherit = 'product.template'

    quote_only = fields.Boolean(
        string='Request a Quote',
        help='Show a Request a Quote button instead of Add to Cart on the '
             'website. The visitor sends an enquiry that creates a lead, and '
             'the product cannot be added to the cart or the wishlist.')

    def _website_show_quick_add(self):
        """Hide the quick add button of a product sold on quotation."""
        return not self.quote_only and super()._website_show_quick_add()
