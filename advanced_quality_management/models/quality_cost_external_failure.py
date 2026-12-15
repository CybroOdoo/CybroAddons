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
from odoo.exceptions import ValidationError


class QualityCostExternalFailure(models.Model):
    _name = 'quality.cost.external.failure'
    _description = 'External Failure Cost'

    complaint_ref = fields.Char(string='Complaint Reference', required=True,
                                help='Customer complaint reference identifier or related ticket/ref.')
    refund_amount = fields.Float(default=0.0,
                                 help='The refund amount paid back to the customer.')
    replacement_cost = fields.Float(default=0.0,
                                    help='The cost incurred to manufacture/ship a replacement product to the customer.')
    support_cost = fields.Float(default=10.0,
                                help='Administrative/technical support costs incurred to handle the customer issue.')
    total_cost = fields.Float(compute='_compute_total_cost', store=True,
                              help='Sum of refund, replacement, and support costs.')

    product_id = fields.Many2one('product.product', required=True,
                                 help='The product that failed externally (returned by customer).')
    date = fields.Date(default=fields.Date.context_today, required=True,
                       help='The date when this external failure cost was recorded.')
    vendor_id = fields.Many2one('res.partner',
                                help='Vendor who originally supplied the components or product (if applicable).')
    alert_id = fields.Many2one('quality.alert', string='Quality Alert Reference',
                               help='Quality alert associated with this external failure.')
    picking_id = fields.Many2one('stock.picking', string='Transfer',
                                 help='The customer return incoming picking record.')
    sale_id = fields.Many2one('sale.order', string='Sale Order',
                              help='The original customer sale order reference.')
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, required=True,
                                 help='Company under which this external failure cost is registered.')
    quality_cost_id = fields.Many2one('quality.cost', string='Quality Cost Reference', ondelete='cascade',
                                      help='Link to the consolidated monthly Cost of Quality summary record.')

    @api.constrains('picking_id', 'alert_id', 'product_id')
    def _check_customer_return(self):
        """
        Validate that the quality check/picking is a customer return.
        Only returned products can have external failure costs associated with them.
        """
        for record in self:
            picking = record.picking_id
            if not picking and record.alert_id and record.alert_id.check_id:
                picking = record.alert_id.check_id.picking_id

            if not picking:
                raise ValidationError(
                    self.env._("A customer return transfer (picking) is required to record an external failure cost."))

            is_return = picking.picking_type_id.code == 'incoming' and picking.location_id.usage == 'customer'
            if not is_return:
                raise ValidationError(self.env._("You can only add external failure costs if the product is "
                                                 "returned from the customer (incoming receipt from a customer "
                                                 "location)."))

    @api.depends('refund_amount', 'replacement_cost', 'support_cost')
    def _compute_total_cost(self):
        """
        Compute the total external failure cost by summing refund_amount,
        replacement_cost, and support_cost.
        """
        for record in self:
            record.total_cost = record.refund_amount + record.replacement_cost + record.support_cost

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """
        Automatically populate partner/vendor and dynamic cost defaults when a product is selected.
        Refund amount defaults to sale price. Replacement cost defaults to 0 if stock is available,
        otherwise cost price. Support cost defaults to 10.
        """
        if self.product_id:
            if self.product_id.seller_ids:
                self.vendor_id = self.product_id.seller_ids[0].partner_id
            elif self.product_id.product_tmpl_id.seller_ids:
                self.vendor_id = self.product_id.product_tmpl_id.seller_ids[0].partner_id

            self.refund_amount = self.product_id.list_price
            self.replacement_cost = 0.0 if self.product_id.qty_available > 0.0 else self.product_id.standard_price
            self.support_cost = 10.0

    @api.model_create_multi
    def create(self, vals_list):
        """
        Create external failure cost records. Overridden to handle auto-population of
        picking, sale order, vendor, parent quality cost, and cost defaults if not explicitly provided.
        """
        for vals in vals_list:
            # Auto-populate picking_id from alert if not provided
            if not vals.get('picking_id') and vals.get('alert_id'):
                alert = self.env['quality.alert'].browse(vals.get('alert_id'))
                if alert and alert.check_id and alert.check_id.picking_id:
                    vals['picking_id'] = alert.check_id.picking_id.id

            # Auto-populate sale_id from picking if not provided
            if vals.get('picking_id') and not vals.get('sale_id'):
                picking = self.env['stock.picking'].browse(vals.get('picking_id'))
                if picking and picking.sale_id:
                    vals['sale_id'] = picking.sale_id.id

            product = self.env['product.product'].browse(vals.get('product_id')) if vals.get('product_id') else False
            if product:
                if 'refund_amount' not in vals or vals.get('refund_amount') == 0.0:
                    vals['refund_amount'] = product.list_price
                if 'replacement_cost' not in vals or vals.get('replacement_cost') == 0.0:
                    vals['replacement_cost'] = 0.0 if product.qty_available > 0.0 else product.standard_price

            if 'support_cost' not in vals:
                vals['support_cost'] = 10.0

            if not vals.get('vendor_id'):
                # Try to auto-populate vendor
                alert = self.env['quality.alert'].browse(vals.get('alert_id')) if vals.get('alert_id') else False
                picking = self.env['stock.picking'].browse(vals.get('picking_id')) if vals.get('picking_id') else False
                if alert and alert.check_id and alert.check_id.picking_id and alert.check_id.picking_id.partner_id:
                    vals['vendor_id'] = alert.check_id.picking_id.partner_id.id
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

                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=product,
                    vendor=vendor,
                    date_val=date_val
                )
                vals['quality_cost_id'] = parent.id
        records = super().create(vals_list)
        records.quality_cost_id._notify_lines_changed()
        return records

    def write(self, vals):
        """
        Write external failure cost records. Overridden to handle sale order auto-population and
        re-association of the parent quality cost record if key fields change.
        """
        if 'picking_id' in vals and vals.get('picking_id') and not vals.get('sale_id'):
            picking = self.env['stock.picking'].browse(vals.get('picking_id'))
            if picking and picking.sale_id:
                vals['sale_id'] = picking.sale_id.id

        res = super().write(vals)
        if any(f in vals for f in ['product_id', 'vendor_id', 'date']):
            for record in self:
                parent = self.env['quality.cost']._find_or_create_quality_cost(
                    product=record.product_id,
                    vendor=record.vendor_id,
                    date_val=record.date
                )
                if record.quality_cost_id != parent:
                    record.quality_cost_id = parent.id
        self.quality_cost_id._notify_lines_changed()
        return res
