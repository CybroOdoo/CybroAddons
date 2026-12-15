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
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    """Inherits product.template."""
    _inherit = 'product.template'

    def default_pack_location(self):
        """Sets the default value for the 'location_id' field based
        on the current user's warehouse."""
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1)
        if warehouse:
            return warehouse.lot_stock_id.id

    is_pack = fields.Boolean(string='Is a Pack', help="The product is a pack.")
    pack_price = fields.Integer(
        compute='_compute_pack_price', store=True,
        help="Total price of products inside the pack")
    pack_products_ids = fields.One2many(
        'pack.product', 'product_tmpl_id',
        copy=True, help="Products inside the pack")
    pack_quantity = fields.Integer(
        help="Pack quantity available")
    pack_location_id = fields.Many2one(
        'stock.location',
        domain=[('usage', 'in', ['internal', 'transit'])],
        default=lambda self: self.default_pack_location(),
        help="Warehouse", string="Warehouse")

    @api.depends('pack_products_ids', 'pack_products_ids.price')
    def _compute_pack_price(self):
        """It is to set total price of the pack according to the
        products in the pack."""
        for record in self:
            record.pack_price = sum(line.price for line in record.pack_products_ids)

    @api.model_create_multi
    def create(self, vals_list):
        records_values = vals_list if isinstance(vals_list, list) else [vals_list]

        for vals in records_values:
            if vals.get('is_pack'):
                if not vals.get('pack_products_ids'):
                    raise UserError(self.env._('You need to add at least one product in the pack.'))
                if vals.get('type') == 'service':
                    raise UserError(self.env._('You cannot define a pack product as a service.'))

        return super().create(vals_list)

    def write(self, values):
        """Here, the write function is overridden to determine if
        there is at least one product inside the package."""
        res = super().write(values)
        for record in self:
            if record.is_pack:
                if not record.pack_products_ids:
                    raise UserError(self.env._(
                        'You need to add at least one product in the pack.'))
                if record.type == 'service':
                    raise UserError(
                        self.env._('You cannot define a pack product as a service.'))
        return res

    def action_update_price_product(self):
        """Updates the 'list_price' field of the current object
         based on the value of the 'pack_price' field on button click."""
        for record in self:
            record.list_price = record.pack_price

    def action_get_quantity(self):
        """It is to return the pack quantity."""
        for record in self:
            storable_lines = record.pack_products_ids.filtered(
                lambda l: l.product_id.is_storable and l.quantity > 0
            )
            if not storable_lines:
                record.pack_quantity = 0
                continue
            record.pack_quantity = max(0, min(
                int(line.qty_available / line.quantity) for line in storable_lines
            ))

    def action_update_quantity(self):
        """It is to return the updated pack quantity."""
        for record in self:
            product_id = len(
                record.product_variant_ids) == 1 and record.product_variant_id.id
            location_id = record.pack_location_id.id
            if not location_id:
                warehouse = self.env['stock.warehouse'].search(
                    [('company_id', '=', self.env.company.id)], limit=1)
                location_id = warehouse.lot_stock_id.id
                if not location_id:
                    raise UserError(self.env._(
                        'You need to select the location to update'
                        ' the pack quantity.'))
            self.env['stock.quant'].with_context(inventory_mode=True).sudo().create({
                'product_id': product_id,
                'location_id': location_id,
                'inventory_quantity': record.pack_quantity,
            })

    @api.onchange('pack_location_id')
    def _onchange_pack_location_id(self):
        """It is to change the available quantity based on location."""
        for line in self.pack_products_ids:
            stock_quant = self.env['stock.quant'].search(
                [('product_id', '=', line.product_id.id),
                 ('location_id', '=', self.pack_location_id.id)])
            if stock_quant:
                line.total_available_quantity = stock_quant.quantity
            else:
                line.total_available_quantity = stock_quant.quantity
