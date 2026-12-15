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
from odoo import models, fields, api


class QualityCostInternalFailure(models.Model):
    _name = 'quality.cost.internal.failure'
    _description = 'Internal Failure Cost'

    failure_type = fields.Selection([
        ('scrap', 'Scrap'),
        ('rework', 'Rework'),
        ('production_loss', 'Production Loss'),
        ('material_waste', 'Material Waste'),
        ('retesting', 'Retesting'),
        ('return_to_vendor', 'Return to Vendor')
    ], required=True, default='rework',
        help='The category of internal failure (e.g., Scrap, Rework, Production Loss, Waste).')

    product_id = fields.Many2one('product.product', required=True,
                                 help='The product affected by the internal failure.')
    failed_qty = fields.Float(string='Failed Quantity', default=1.0,
                              help='The quantity of product that failed the inspection.')
    rework_cost = fields.Float(default=0.0,
                               help='The estimated cost required to repair/rework the failed product.')
    material_loss = fields.Float(default=0.0,
                                 help='Calculated cost representing material value loss of failed products.')
    delay_cost = fields.Float(
        default=0.0,
        help='Indirect cost resulting from delay or scheduling interruptions caused by this failure.'
    )
    total_cost = fields.Float(string='Total Failure Cost', compute='_compute_total_cost', store=True,
                              help='The sum of rework cost, material loss, and delay cost for this failure.')

    date = fields.Date(default=fields.Date.context_today, required=True,
                       help='The date when this failure cost was recorded.')
    vendor_id = fields.Many2one('res.partner',
                                help='The vendor associated with the failure, or responsible partner.')
    production_id = fields.Many2one('mrp.production', string='Manufacturing Order',
                                    help='The Manufacturing Order that caused the internal failure.')
    check_id = fields.Many2one('quality.check', string='Quality Check Reference',
                               help='Reference to the quality check where this failure was caught.')
    picking_id = fields.Many2one('stock.picking', string='Transfer',
                                 help='Stock picking/transfer associated with this failure.')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True,
                                 help='Company under which this internal failure cost is registered.')
    quality_cost_id = fields.Many2one('quality.cost', string='Quality Cost Reference', ondelete='cascade',
                                      help='Link to the consolidated monthly Cost of Quality summary record.')

    @api.depends('rework_cost', 'material_loss', 'delay_cost')
    def _compute_total_cost(self):
        """
        Compute the total internal failure cost by summing up rework_cost,
        material_loss, and delay_cost.
        """
        for record in self:
            record.total_cost = record.rework_cost + record.material_loss + record.delay_cost

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """
        Automatically populate the vendor when a product is selected.
        """
        if self.product_id:
            if self.product_id.seller_ids:
                self.vendor_id = self.product_id.seller_ids[0].partner_id
            elif self.product_id.product_tmpl_id.seller_ids:
                self.vendor_id = self.product_id.product_tmpl_id.seller_ids[0].partner_id

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create internal failure cost records. Overridden to handle vendor mapping for
        manufacturing orders and association/creation of the parent quality cost record.
        """
        for vals in vals_list:
            product = self.env['product.product'].browse(vals.get('product_id')) if vals.get('product_id') else False
            production = self.env['mrp.production'].browse(vals.get('production_id')) if vals.get(
                'production_id') else False

            if production:
                vals['vendor_id'] = production.user_id.partner_id.id if production.user_id else False
            elif not vals.get('vendor_id'):
                # Try to auto-populate vendor
                check = self.env['quality.check'].browse(vals.get('check_id')) if vals.get('check_id') else False
                picking = self.env['stock.picking'].browse(vals.get('picking_id')) if vals.get('picking_id') else False
                if check and check.picking_id and check.picking_id.partner_id:
                    vals['vendor_id'] = check.picking_id.partner_id.id
                elif picking and picking.partner_id:
                    vals['vendor_id'] = picking.partner_id.id
                elif product:
                    if product.seller_ids:
                        vals['vendor_id'] = product.seller_ids[0].partner_id.id
                    elif product.product_tmpl_id.seller_ids:
                        vals['vendor_id'] = product.product_tmpl_id.seller_ids[0].partner_id.id

            if not vals.get('quality_cost_id'):
                vendor = self.env['res.partner'].browse(vals.get('vendor_id')) if vals.get('vendor_id') else False
                date_val = fields.Date.to_date(vals.get('date')) if vals.get('date') else fields.Date.today()
                production = self.env['mrp.production'].browse(vals.get('production_id')) if vals.get(
                    'production_id') else False

                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=product,
                    vendor=vendor,
                    production=production,
                    date_val=date_val
                )
                vals['quality_cost_id'] = parent.id
        records = super().create(vals_list)
        records.quality_cost_id._notify_lines_changed()
        return records

    def write(self, vals):
        """
        Write to internal failure cost records. Overridden to handle vendor mapping for
        manufacturing orders and re-association of the parent quality cost record if key fields change.
        """
        if 'production_id' in vals and vals.get('production_id'):
            production = self.env['mrp.production'].browse(vals.get('production_id'))
            vals['vendor_id'] = production.user_id.partner_id.id if production.user_id else False
        res = super().write(vals)
        if any(f in vals for f in ['product_id', 'vendor_id', 'production_id', 'date']):
            for record in self:
                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=record.product_id,
                    vendor=record.vendor_id,
                    production=record.production_id,
                    date_val=record.date
                )
                if record.quality_cost_id != parent:
                    record.quality_cost_id = parent.id
        self.quality_cost_id._notify_lines_changed()
        return res
