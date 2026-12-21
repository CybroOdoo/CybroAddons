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
from odoo.exceptions import ValidationError


class FreightSurcharge(models.Model):
    """A surcharge the customer pays on the shipment (fuel, customs, liftgate...).

    One list for the whole shipment: its total is added to every carrier offer, so the customer
    compares the same extras on each option on the printed and e-mailed sheet."""
    _name = 'freight.surcharge'
    _description = "Freight Shipment Surcharge"
    _order = 'picking_id, id'

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade', index=True,
                                 domain=[('is_freight', '=', True)])
    product_id = fields.Many2one(
        'product.product', string="Surcharge", required=True,
        domain=lambda self: [('categ_id', 'child_of', self.env.ref('freight_management_system.product_category_charges').id),
                             ('id', '!=', self.env.ref('freight_management_system.product_charge_line_haul').id)])
    name = fields.Char(compute='_compute_name', store=True, readonly=False)
    currency_id = fields.Many2one(
        'res.currency', string="Currency", compute='_compute_currency_id', store=True, readonly=False,
        help="The currency the surcharge is typed in. It starts as the quotation currency; the customer's "
             "price is added up in the quotation currency.")
    budget_currency_id = fields.Many2one(
        'res.currency', string="Quotation Currency", compute='_compute_amount_budget')
    amount = fields.Monetary(string="Amount", required=True)
    amount_budget = fields.Monetary(
        string="Amount (quotation currency)", compute='_compute_amount_budget', currency_field='budget_currency_id')
    source = fields.Selection(
        [('manual', "Added by hand"), ('collect', "Collection (our vehicle)"), ('deliver', "Delivery (our vehicle)"),
         ('customs', "Customs clearance"), ('customs_import', "Import customs clearance"), ('dg', "Dangerous goods handling")],
        default='manual', required=True,
        help="Collection and delivery lines are worked out from the route, the weight and the company rates.")
    basis = fields.Char(readonly=True, help="How the amount was worked out.")
    locked = fields.Boolean(
        string="Amount Edited", readonly=True, copy=False,
        help="The amount was changed by hand: it is no longer recalculated from the route.")

    @api.constrains('amount')
    def _check_amount(self):
        """A surcharge adds to the customer's price: it cannot be negative."""
        for line in self:
            if line.amount < 0:
                raise ValidationError(_("The amount of %s cannot be negative.", line.display_name))

    def write(self, vals):
        """An amount changed by hand is no longer recalculated from the route."""
        if 'amount' in vals and not self.env.context.get('freight_handling_sync'):
            vals = dict(vals, locked=True)
        return super().write(vals)

    @api.depends('picking_id')
    def _compute_currency_id(self):
        for line in self:
            line.currency_id = (line.currency_id or line.picking_id.freight_budget_currency_id
                                or line.picking_id.company_id.currency_id)

    @api.depends('amount', 'currency_id', 'picking_id.freight_budget_currency_id', 'picking_id.company_id')
    def _compute_amount_budget(self):
        today = fields.Date.context_today(self)
        for line in self:
            picking = line.picking_id
            target = picking.freight_budget_currency_id or picking.company_id.currency_id
            line.budget_currency_id = target
            line.amount_budget = (line.currency_id or target)._convert(line.amount, target, picking.company_id, today)

    @api.depends('product_id')
    def _compute_name(self):
        for line in self:
            line.name = line.product_id.display_name or line.name
