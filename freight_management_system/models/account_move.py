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


class AccountMove(models.Model):
    """Link customer invoices and carrier bills to freight shipments, and compare a bill with the quote."""
    _inherit = 'account.move'

    freight_shipment_id = fields.Many2one(
        'stock.picking', string="Freight Shipment", index='btree_not_null', copy=False,
        domain=[('is_freight', '=', True)])
    freight_customs_bill = fields.Boolean(
        string="Customs Broker Bill", copy=False,
        help="The bill of the customs broker (CHA), not of the carrier: not compared with the carrier quote.")
    freight_route = fields.Char(related='freight_shipment_id.freight_route')
    freight_quoted_amount = fields.Monetary(
        compute='_compute_freight_quote_check', string="Quoted", groups='account.group_account_invoice', compute_sudo=True,
        help="Carrier cost agreed when the shipment was booked.")
    freight_bill_variance = fields.Monetary(compute='_compute_freight_quote_check', string="Variance",
                                            groups='account.group_account_invoice', compute_sudo=True)

    @api.depends('freight_shipment_id.freight_cost', 'amount_untaxed', 'move_type', 'currency_id')
    def _compute_freight_quote_check(self):
        for move in self:
            if move.move_type == 'in_invoice' and move.freight_shipment_id and not move.freight_customs_bill:
                shipment = move.freight_shipment_id
                move.freight_quoted_amount = shipment.currency_id._convert(
                    shipment.freight_cost, move.currency_id, shipment.company_id,
                    move.invoice_date or fields.Date.context_today(move))
                move.freight_bill_variance = move.amount_untaxed - move.freight_quoted_amount
            else:
                move.freight_quoted_amount = 0.0
                move.freight_bill_variance = 0.0
