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

from odoo import models


class ThemeLego(models.AbstractModel):
    """ Abstract model that serves as the base class for the website header.
        It inherits from the 'theme.utils' class."""
    _inherit = 'theme.utils'

    def _theme_lego_post_copy(self, mod):
        """ It enables the default website header view,
            which is responsible for showing the header of the website """
        self.enable_view('theme_lego.template_header_default_inherited')
        # v19 Lego shop showed the price range filter (core website_sale view)
        self.enable_view('website_sale.filter_products_price')
        # v19 Lego had no pricelist selector in the header (it is in the shop toolbar now)
        self.disable_view('website_sale.header_pricelist_selector')