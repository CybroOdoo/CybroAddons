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
from odoo import models


class ProductProduct(models.Model):
    """Keep the variants sold on quotation out of the cart."""
    _inherit = 'product.product'

    def _website_show_quick_add(self):
        """Hide the quick add button of a variant sold on quotation."""
        return not self.quote_only and super()._website_show_quick_add()

    def _is_add_to_cart_allowed(self):
        """Refuse a variant sold on quotation, whoever the user is."""
        return not self.quote_only and super()._is_add_to_cart_allowed()
