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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models

TEXTILE_PROCESS_SELECTION = [
    ('none', 'None / Standard'),
    ('spinning', 'Spinning'),
    ('weaving', 'Weaving'),
    ('knitting', 'Knitting'),
]

CATEGORY_TO_MATERIAL_TYPE = {
    'textile_base.product_category_raw_fiber': 'raw_fiber',
    'textile_base.product_category_yarn': 'yarn',
    'textile_base.product_category_greige_fabric': 'greige_fabric',
    'textile_base.product_category_finished_fabric': 'finished_fabric',
    'textile_base.product_category_dyes_chemicals': 'dyes_chemicals',
    'textile_base.product_category_trims_accessories': 'trims',
    'textile_base.product_category_packaging': 'packaging',
}

CATEGORY_NAME_TO_MATERIAL_TYPE = {
    'raw fiber': 'raw_fiber',
    'yarn': 'yarn',
    'greige fabric': 'greige_fabric',
    'finished fabric': 'finished_fabric',
    'dyes & chemicals': 'dyes_chemicals',
    'trims & accessories': 'trims',
    'packaging': 'packaging',
}


class ProductCategory(models.Model):
    """Extend product categories with a default textile process."""

    _inherit = 'product.category'

    default_textile_process = fields.Selection(
        selection=TEXTILE_PROCESS_SELECTION,
        default='none',
        help='Default textile process assigned to products created in this category.',
    )


class ProductTemplate(models.Model):
    """Extend product templates with textile material attributes."""

    _inherit = 'product.template'

    is_material = fields.Boolean(string='Material')
    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        help='Fabric type of this material.',
    )
    textile_process_type = fields.Selection(
        selection=TEXTILE_PROCESS_SELECTION,
        default='none',
        tracking=True,
        help='Textile manufacturing process used for this product.',
    )
    material_type = fields.Selection(
        selection=[
            ('raw_fiber', 'Raw Fiber'),
            ('yarn', 'Yarn'),
            ('greige_fabric', 'Greige Fabric'),
            ('finished_fabric', 'Finished Fabric'),
            ('dyes_chemicals', 'Dyes & Chemicals'),
            ('trims', 'Trims & Accessories'),
            ('packaging', 'Packaging'),
            ('other', 'Other Material'),
        ],
        tracking=True,
    )
    material_composition = fields.Char(string='Composition')
    material_spec = fields.Char(
        string='Technical Specification',
        help='Yarn count, GSM, width, or construction details.',
    )

    def _get_material_type_from_category(self, category):
        """Return the material_type matching a category or its ancestors."""
        if not category:
            return False
        xmlid_map = {}
        for xmlid, mtype in CATEGORY_TO_MATERIAL_TYPE.items():
            rec = self.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                xmlid_map[rec.id] = mtype

        current = category
        while current:
            if current.id in xmlid_map:
                return xmlid_map[current.id]
            name_key = (current.name or '').strip().lower()
            if name_key in CATEGORY_NAME_TO_MATERIAL_TYPE:
                return CATEGORY_NAME_TO_MATERIAL_TYPE[name_key]
            current = current.parent_id
        return False

    @api.onchange('categ_id')
    def _onchange_categ_id_textile_process(self):
        """Apply the category's default textile process when selected."""
        if self.categ_id and self.categ_id.default_textile_process and self.categ_id.default_textile_process != 'none':
            self.textile_process_type = self.categ_id.default_textile_process

    @api.onchange('categ_id')
    def _onchange_categ_id_material_type(self):
        """Derive material_type from the chosen product category."""
        for template in self:
            material_type = template._get_material_type_from_category(template.categ_id)
            if material_type:
                template.material_type = material_type

    @api.onchange('is_material')
    def _onchange_is_material_defaults(self):
        """Ensure textile materials are purchasable and inventory-tracked."""
        for template in self:
            if template.is_material:
                template.purchase_ok = True
                if template.type == 'consu' and not template.is_storable:
                    template.is_storable = True

    @api.model_create_multi
    def create(self, vals_list):
        """Populate material and category defaults without mutating dicts."""
        prepared_vals_list = []
        for vals in vals_list:
            prepared = dict(vals)
            if prepared.get('is_material'):
                prepared.setdefault('purchase_ok', True)
                if prepared.get('type', 'consu') == 'consu':
                    prepared.setdefault('is_storable', True)
            if prepared.get('categ_id') and not prepared.get('material_type'):
                category = self.env['product.category'].browse(prepared['categ_id'])
                material_type = self._get_material_type_from_category(category)
                if material_type:
                    prepared['material_type'] = material_type
            prepared_vals_list.append(prepared)
        return super().create(prepared_vals_list)

    def write(self, vals):
        """Sync material_type on categ_id change unless overridden."""
        if 'categ_id' in vals and 'material_type' not in vals:
            category = self.env['product.category'].browse(vals['categ_id'])
            material_type = self._get_material_type_from_category(category)
            if material_type:
                vals = dict(vals, material_type=material_type)
        return super().write(vals)
