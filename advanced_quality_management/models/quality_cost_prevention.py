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


class QualityCostPrevention(models.Model):
    _name = 'quality.cost.prevention'
    _description = 'Prevention Cost'

    name = fields.Char(
        string='Cost Name', required=True,
        help='Name or title of the quality prevention action (e.g. employee training, supplier audit).'
    )
    product_id = fields.Many2one(
        'product.product',
        help='The product whose manufacturing or procurement process is improved by this prevention cost.'
    )
    date = fields.Date(default=fields.Date.context_today, required=True,
                       help='The date on which this prevention cost was recorded.')
    cost_amount = fields.Float(required=True,
                               help='The actual monetary cost spent on this prevention action.')
    description = fields.Text(help='Details or rationale behind this prevention expenditure.')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True,
                                 help='Company under which this prevention cost is registered.')
    quality_cost_id = fields.Many2one('quality.cost', string='Quality Cost Reference', ondelete='cascade',
                                      help='Link to the consolidated monthly Cost of Quality summary record.')

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create prevention cost records. Overridden to handle auto-population of
        the parent quality cost record based on the selected product and date.
        """
        for vals in vals_list:
            if not vals.get('quality_cost_id'):
                product = self.env['product.product'].browse(vals.get('product_id')) if vals.get(
                    'product_id') else False
                date_val = fields.Date.to_date(vals.get('date')) if vals.get('date') else fields.Date.today()
                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=product,
                    date_val=date_val
                )
                vals['quality_cost_id'] = parent.id
        records = super().create(vals_list)
        records.quality_cost_id._notify_lines_changed()
        return records

    def write(self, vals):
        """
        Write to prevention cost records. Overridden to handle re-association of
        the parent quality cost record if key fields change.
        """
        res = super().write(vals)
        if any(f in vals for f in ['product_id', 'date']):
            for record in self:
                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=record.product_id,
                    date_val=record.date
                )
                if record.quality_cost_id != parent:
                    record.quality_cost_id = parent.id
        self.quality_cost_id._notify_lines_changed()
        return res
