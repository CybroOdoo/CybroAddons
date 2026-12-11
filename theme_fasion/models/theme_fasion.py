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


class ThemeFashion(models.AbstractModel):
    """Inherit the model theme.utils for adding new header file"""
    _inherit = 'theme.utils'

    def _theme_fasion_post_copy(self, mod):
        """Activate Fashion's layout on the website receiving the theme."""
        # A website may already use any of Odoo's header/footer presets.
        # Disable all of them, not just the default header, before enabling
        # the theme's replacements. Theme utilities scope these changes to
        # the current website through copy-on-write views.
        for xml_id in self._header_templates + self._footer_templates:
            self.disable_view(xml_id)
        self.enable_view(
            'theme_fasion.template_header_hamburger_oe_structure_header_fashion')
        self.enable_view('theme_fasion.fashion_footer_layout')


class Website(models.Model):
    _inherit = 'website'

    category_ids = fields.Many2many(
        'product.public.category', 'theme_fasion_website_category_rel',
        'website_id', 'category_id', string="Fashion Categories",
    )
    smart_clothing_ids = fields.One2many("smart.clothing", "website_id")
    insta_shopping_ids = fields.One2many("insta.shopping", "website_id")


class SmartClothing(models.Model):
    _name = 'smart.clothing'
    _description = "Smart Clothing"

    website_id = fields.Many2one("website", ondelete="cascade")
    category_id = fields.Many2one("product.public.category", string="Category")
    product_ids = fields.Many2many("product.template", string="Products")


class InstaShopping(models.Model):
    _name = 'insta.shopping'
    _description = "Instagram Shopping"

    website_id = fields.Many2one("website", ondelete="cascade")
    image_1920 = fields.Image(string="Image", max_width=1920, max_height=1920)
    insta_link = fields.Char(string="Instagram Link")
