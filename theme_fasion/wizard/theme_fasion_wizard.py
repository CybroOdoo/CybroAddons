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


class ThemeFashionWizard(models.TransientModel):
    """Configure the fashion snippets for a website."""

    _name = "theme.fashion.wizard"
    _description = "Theme Fashion Configuration"

    website_id = fields.Many2one("website", required=True)
    category_ids = fields.Many2many(related="website_id.category_ids", readonly=False)
    smart_clothing_ids = fields.One2many(
        related="website_id.smart_clothing_ids", readonly=False,
    )
    insta_shopping_ids = fields.One2many(
        related="website_id.insta_shopping_ids", readonly=False,
    )
