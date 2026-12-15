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


class QualityCostAppraisal(models.Model):
    _name = 'quality.cost.appraisal'
    _description = 'Appraisal Cost'

    check_id = fields.Many2one('quality.check', string='Quality Check Reference', required=True,
                               help='The quality check record that triggered this appraisal cost.')
    inspection_cost = fields.Float(default=0.0,
                                   help='Standard setup/overhead cost associated with executing this check.')
    labor_cost = fields.Float(default=0.0,
                              help='Labor cost calculated for executing this check.')
    test_cost = fields.Float(default=0.0,
                             help='Testing consumables or external testing fees for this check.')
    total_cost = fields.Float(compute='_compute_total_cost', store=True,
                              help='The sum of inspection, labor, and testing costs for this check.')

    product_id = fields.Many2one('product.product', related='check_id.product_id', string='Product', store=True,
                                 readonly=True, help='The product inspected.')
    vendor_id = fields.Many2one('res.partner',
                                help='Vendor who supplied the product (only relevant for incoming quality checks).')
    production_id = fields.Many2one('mrp.production', related='check_id.production_id', string='Manufacturing Order',
                                    store=True, readonly=True,
                                    help='The manufacturing order being inspected (only relevant for '
                                         'in-process/finished checks).')
    date = fields.Date(default=fields.Date.context_today, required=True,
                       help='The date when this appraisal cost was recorded.')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True,
                                 help='Company under which this appraisal cost is registered.')
    quality_cost_id = fields.Many2one('quality.cost', string='Quality Cost Reference', ondelete='cascade',
                                      help='Link to the consolidated monthly Cost of Quality summary record.')

    @api.depends('inspection_cost', 'labor_cost', 'test_cost')
    def _compute_total_cost(self):
        """
        Compute the total appraisal cost by summing up inspection_cost,
        labor_cost, and test_cost.
        """
        for record in self:
            record.total_cost = record.inspection_cost + record.labor_cost + record.test_cost

    @api.onchange('check_id', 'production_id')
    def _onchange_check_production(self):
        """
        Automatically clear vendor_id if production_id is set.
        """
        if self.production_id or (self.check_id and self.check_id.production_id):
            self.vendor_id = False

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create appraisal cost records. Overridden to handle auto-population of
        the parent quality cost record based on product, vendor, manufacturing order, and date.
        """
        for vals in vals_list:
            check = self.env['quality.check'].browse(vals.get('check_id')) if vals.get('check_id') else False
            production = check.production_id if check else (
                self.env['mrp.production'].browse(vals.get('production_id')) if vals.get('production_id') else False)

            # If manufacturing check or manufacturing order is set, do not add any vendor
            if production:
                vals['vendor_id'] = False

            if not vals.get('quality_cost_id'):
                product = check.product_id if check else (
                    self.env['product.product'].browse(vals.get('product_id')) if vals.get('product_id') else False)
                date_val = fields.Date.to_date(vals.get('date')) if vals.get('date') else fields.Date.today()
                vendor = self.env['res.partner'].browse(vals.get('vendor_id')) if vals.get('vendor_id') else False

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
        Write to appraisal cost records. Overridden to handle re-association of
        the parent quality cost record if key fields change.
        """
        # If manufacturing check or order is set, vendor must be cleared
        if 'production_id' in vals and vals['production_id']:
            vals['vendor_id'] = False
        if 'check_id' in vals and vals['check_id']:
            check = self.env['quality.check'].browse(vals['check_id'])
            if check.production_id:
                vals['vendor_id'] = False

        res = super().write(vals)
        if any(f in vals for f in ['check_id', 'vendor_id', 'date', 'production_id']):
            for record in self:
                # Force vendor_id to False if production_id is present
                if record.production_id and record.vendor_id:
                    record.vendor_id = False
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
