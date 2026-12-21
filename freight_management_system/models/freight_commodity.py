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
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .freight_access import can_maintain_customs, can_maintain_dg
from .freight_dg import (
    DG_PACKING_GROUPS,
    is_valid_un_number,
    normalize_un_number,
)


class FreightCommodityCategory(models.Model):
    """Group of commodities (general cargo, dangerous goods...) with its default handling rules."""
    _name = 'freight.commodity.category'
    _description = "Commodity Class"
    _parent_name = 'parent_id'
    _parent_store = True
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    parent_id = fields.Many2one('freight.commodity.category', string="Parent Class",
                                ondelete='restrict', index=True)
    parent_path = fields.Char(index=True, unaccent=False)
    child_ids = fields.One2many('freight.commodity.category', 'parent_id', string="Sub-classes")
    is_hazardous = fields.Boolean(string="Hazardous", help="Commodities in this class are dangerous goods.")
    commodity_count = fields.Integer(compute='_compute_commodity_count')

    def _compute_commodity_count(self):
        data = self.env['freight.commodity']._read_group(
            [('category_id', 'child_of', self.ids)], ['category_id'], ['__count'])
        counts = {category.id: count for category, count in data}
        for category in self:
            category.commodity_count = sum(
                counts.get(child.id, 0) for child in self.search([('id', 'child_of', category.id)]))

    @api.constrains('parent_id')
    def _check_parent_id(self):
        if self._has_cycle():
            raise ValidationError(_("A class cannot be its own parent."))

    def action_view_commodities(self):
        """Open the commodities of this category."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': 'freight.commodity',
            'view_mode': 'list,form',
            'domain': [('category_id', 'child_of', self.id)],
            'context': {'default_category_id': self.id},
        }


class FreightCommodity(models.Model):
    """A commodity that can be shipped, with its dangerous goods details and handling needs."""
    _name = 'freight.commodity'
    _description = "Freight Commodity"
    _inherit = ['mail.thread']
    _order = 'category_id, name'

    name = fields.Char(required=True, translate=True, tracking=True)
    active = fields.Boolean(default=True)
    category_id = fields.Many2one('freight.commodity.category', string="Class", required=True,
                                  index=True, tracking=True)
    use_for = fields.Char(string="When to use", translate=True,
                          help="Examples of goods for this commodity, shown when choosing cargo lines.")
    hs_code = fields.Char(string="HS Code", help="Harmonized System customs code.")
    is_hazardous = fields.Boolean(
        string="Dangerous Goods", compute='_compute_is_hazardous', store=True, readonly=False, tracking=True,
        help="Follows the class of the commodity; tick or untick it for this commodity. The cargo lines "
             "start from it, and each shipment can still correct it.")
    dg_generic = fields.Boolean(
        string="Details per Shipment", default=False,
        help="A catch-all dangerous commodity (for example 'Flammable Liquids'): the UN number and the "
             "other details are entered on each cargo line instead of here.")
    un_number = fields.Char(string="UN Number", help="Four digits, for example UN1263.")
    proper_shipping_name = fields.Char(string="Proper Shipping Name")
    hazard_class = fields.Char(string="Hazard Class", help="UN class for dangerous goods, e.g. 3 or 8.")
    subsidiary_risk_class = fields.Char(string="Subsidiary Risk", help="Subsidiary risk class, e.g. 8.")
    packing_group = fields.Selection(DG_PACKING_GROUPS, string="Packing Group")
    flash_point = fields.Float(string="Flash Point (°C)", digits=(6, 1))
    is_limited_quantity = fields.Boolean(string="Limited Quantity")
    is_excepted_quantity = fields.Boolean(string="Excepted Quantity")
    sds_attachment = fields.Binary(string="Safety Data Sheet", attachment=True)
    sds_filename = fields.Char(string="SDS File Name")
    temp_min = fields.Float(string="Min Temp (°C)")
    temp_max = fields.Float(string="Max Temp (°C)")
    weight = fields.Float(string="Weight per piece (kg)")
    volume = fields.Float(string="Volume per piece (m³)")
    note = fields.Text()
    product_id = fields.Many2one('product.product', string="Product", readonly=True, copy=False,
                                 ondelete='restrict', index=True)

    _name_category_unique = models.Constraint(
        'unique(name, category_id)', "This commodity already exists in that class.")

    @api.depends('category_id.is_hazardous')
    def _compute_is_hazardous(self):
        for commodity in self:
            commodity.is_hazardous = commodity.category_id.is_hazardous
            if not commodity.is_hazardous:
                commodity.dg_generic = False

    _DG_FIELDS = {'is_hazardous', 'dg_generic', 'un_number', 'proper_shipping_name', 'hazard_class',
                  'subsidiary_risk_class', 'packing_group', 'flash_point', 'is_limited_quantity',
                  'is_excepted_quantity', 'sds_attachment', 'sds_filename'}

    def _check_dg_rights(self, vals):
        """Only a dangerous-goods manager changes the classification of a commodity."""
        if self._DG_FIELDS & vals.keys() and not can_maintain_dg(self.env):
            raise AccessError(_("Only a Document Verifier can change the dangerous goods details of a commodity."))
        if 'hs_code' in vals and not can_maintain_customs(self.env):
            raise AccessError(_("Only a Document Verifier can change the HS code of a commodity."))

    @api.constrains('is_hazardous', 'dg_generic', 'un_number', 'proper_shipping_name', 'hazard_class')
    def _check_dg_details(self):
        for commodity in self:
            if commodity.un_number and not is_valid_un_number(commodity.un_number):
                raise ValidationError(_("%(name)s: the UN number must be four digits, for example UN1263.",
                                        name=commodity.name))
            if commodity.is_hazardous and not commodity.dg_generic:
                missing = [label for value, label in (
                    (commodity.un_number, _("UN number")),
                    (commodity.proper_shipping_name, _("proper shipping name")),
                    (commodity.hazard_class, _("hazard class"))) if not value]
                if missing:
                    raise ValidationError(_(
                        "%(name)s is dangerous goods: enter the %(missing)s, or tick 'Details per Shipment' "
                        "to enter them on each cargo line.", name=commodity.name, missing=", ".join(missing)))

    @api.constrains('weight', 'volume')
    def _check_dimensions(self):
        """Reject negative weight or volume per piece."""
        for commodity in self:
            if commodity.weight < 0 or commodity.volume < 0:
                raise ValidationError(_("Weight and volume per piece cannot be negative."))

    @api.constrains('temp_min', 'temp_max')
    def _check_temperature(self):
        for commodity in self:
            if commodity.temp_min > commodity.temp_max:
                raise ValidationError(_("The minimum temperature cannot be above the maximum."))

    # ---- product sync -------------------------------------------------
    def _product_vals(self):
        self.ensure_one()
        return {
            'name': self.name,
            'type': 'consu',
            'sale_ok': False,
            'purchase_ok': False,
            'weight': self.weight,
            'volume': self.volume,
            'categ_id': self.env.ref('freight_management_system.product_category_cargo').id,
            'freight_use_for': self.use_for,
            'active': self.active,
        }

    @api.model_create_multi
    def create(self, vals_list):
        """Check the dangerous goods rights and normalise the UN number before creating."""
        for vals in vals_list:
            self._check_dg_rights(vals)
            if vals.get('un_number'):
                vals['un_number'] = normalize_un_number(vals['un_number'])
        commodities = super().create(vals_list)
        for commodity in commodities.filtered(lambda c: not c.product_id):
            commodity.product_id = self.env['product.product'].with_context(default_type=False).create(
                commodity._product_vals())
        return commodities

    def write(self, vals):
        """Check the dangerous goods rights and normalise the UN number before saving."""
        self._check_dg_rights(vals)
        if vals.get('un_number'):
            vals['un_number'] = normalize_un_number(vals['un_number'])
        res = super().write(vals)
        if {'name', 'weight', 'volume', 'use_for', 'active'} & vals.keys():
            for commodity in self.filtered('product_id'):
                commodity.product_id.write(commodity._product_vals())
        return res

    def unlink(self):
        """Delete the commodity together with the product that stands for it."""
        products = self.product_id
        res = super().unlink()
        products.unlink()
        return res

    # ---- migration of the old product-based cargo --------------------
    @api.model
    def _freight_migrate_cargo_products(self):
        """One commodity per existing cargo product (and one class per old cargo
        category), linked to that same product so old shipment lines keep working."""
        Category = self.env['freight.commodity.category']
        root = self.env.ref('freight_management_system.product_category_cargo', raise_if_not_found=False)
        if not root:
            return
        dangerous = self.env.ref('freight_management_system.product_category_cargo_dangerous', raise_if_not_found=False)
        classes = {}
        products = self.env['product.product'].with_context(active_test=False).search(
            [('categ_id', 'child_of', root.id)])
        for categ in products.categ_id:
            if categ == root:
                continue
            klass = Category.search([('name', '=', categ.name)], limit=1)
            classes[categ.id] = klass or Category.create({
                'name': categ.name,
                'is_hazardous': categ == dangerous,
            })
        general = Category.search([('name', '=', 'General Cargo')], limit=1) or Category.create({'name': 'General Cargo'})
        dg_defaults = {}
        for xml_id, vals in (
            ('freight_management_system.product_cargo_dangerous', {
                'un_number': 'UN3077', 'proper_shipping_name': 'Environmentally hazardous substance, solid, n.o.s.',
                'hazard_class': '9', 'packing_group': 'III',
            }),
            ('freight_management_system.product_cargo_flammable', {
                'un_number': 'UN1993', 'proper_shipping_name': 'Flammable liquid, n.o.s.',
                'hazard_class': '3', 'packing_group': 'II',
            }),
            ('freight_management_system.product_cargo_batteries', {
                'un_number': 'UN3480', 'proper_shipping_name': 'Lithium ion batteries',
                'hazard_class': '9', 'packing_group': 'II',
            }),
            ('freight_management_system.product_cargo_corrosives', {
                'un_number': 'UN1760', 'proper_shipping_name': 'Corrosive liquid, n.o.s.',
                'hazard_class': '8', 'packing_group': 'II',
            }),
        ):
            prod = self.env.ref(xml_id, raise_if_not_found=False)
            if prod:
                dg_defaults[prod.id] = vals

        existing = self.with_context(active_test=False).search([('product_id', 'in', products.ids)])
        for commodity in existing:
            if commodity.product_id.id in dg_defaults and not (
                commodity.un_number and commodity.proper_shipping_name and commodity.hazard_class
            ):
                commodity.write({**dg_defaults[commodity.product_id.id], 'dg_generic': False})

        linked = existing.product_id
        for product in products - linked:
            klass = classes.get(product.categ_id.id) or general
            vals = {
                'name': product.name,
                'category_id': klass.id,
                'use_for': product.freight_use_for,
                'weight': product.weight,
                'volume': product.volume,
                'product_id': product.id,
                'active': product.active,
            }
            if product.id in dg_defaults:
                vals.update(dg_defaults[product.id])
            self.create(vals)
