# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    agri_type = fields.Selection([
        ('seed', 'Seed'),
        ('fertilizer', 'Fertilizer'),
        ('pesticide', 'Pesticide'),
        ('feed', 'Feed'),
        ('medicine', 'Medicine'),
        ('produce', 'Produce'),
    ], string='Agriculture Type', help='Marks the product as an agriculture input or produce.')

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        templates._agri_assign_farm_category()
        return templates

    def write(self, vals):
        res = super().write(vals)
        if vals.get('agri_type') or vals.get('is_storable'):
            self._agri_assign_farm_category()
        return res

    def _agri_assign_farm_category(self):
        """Farm products kept in stock move from the default category to their farm category, which follows their
        average cost. A category that was chosen for the product is left alone."""
        default = self.env['product.category']
        for xmlid in ('product.product_category_goods', 'product.product_category_all'):
            default |= self.env.ref(xmlid, raise_if_not_found=False) or default
        for template in self.filtered(lambda t: t.agri_type and t.is_storable):
            if not template.categ_id or template.categ_id in default:
                category = default._agri_get_farm_category(template.agri_type)
                if category:
                    template.categ_id = category
