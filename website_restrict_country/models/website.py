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
from odoo.http import request


class Website(models.Model):
    """
        This class inherited to add some extra fields in the
        website backend
    """
    _inherit = 'website'

    country_ids = fields.Many2many(string="Countries",
                                   comodel_name='res.country',
                                   help='Select a list of countries')
    default_country_id = fields.Many2one(string="Default",
                                         comodel_name='res.country',
                                         help='Set a default country')
    cart_message = fields.Char(
        help='Custom message displayed if the product is not available')

    def _get_restrict_country(self):
        """
            Return the country the current visitor selected in the website
            header, falling back to the website's default country when no
            valid selection is stored in the session.
        """
        self.ensure_one()
        website = self.sudo()
        country_id = request.session.get(
            'website_restrict_country_id') if request else False
        if country_id:
            country = self.env['res.country'].sudo().browse(
                country_id).exists()
            if country and country in website.country_ids:
                return country
        return website.default_country_id
