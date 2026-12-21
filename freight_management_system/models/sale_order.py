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
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    """Link customer quotations and orders to freight shipments."""

    _inherit = 'sale.order'

    freight_shipment_ids = fields.One2many('stock.picking', 'freight_sale_id', string="Freight Shipments")
    freight_docs_data = fields.Json(compute='_compute_freight_docs_data', store=False)

    @api.depends(
        'partner_id.lang',
        'freight_shipment_ids.is_freight',
        'freight_shipment_ids.freight_docs_due_date',
        'freight_shipment_ids.freight_mode',
        'freight_shipment_ids.pickup_partner_id.country_id',
        'freight_shipment_ids.partner_id.country_id',
        'freight_shipment_ids.move_ids.freight_cargo_type',
    )
    def _compute_freight_docs_data(self):
        """Build required customer documents and formatted due date for quotation templates."""
        for order in self:
            shipment = order.freight_shipment_ids.filtered('is_freight')[:1]
            if not shipment:
                order.freight_docs_data = {}
                continue
            order.freight_docs_data = shipment._freight_docs_for_customer()

    def action_confirm(self):
        """Confirm the order. The customer's documents are not needed for this: they are checked before the pickup."""
        res = super().action_confirm()
        # the customer accepted: the carrier quote(s) selected for the quotation are booked now
        for order in self:
            order.freight_shipment_ids.filtered('is_freight')._freight_book_selected()
        return res

    def action_quotation_send(self):
        """Ensure required documents have a due date before sending the quotation."""
        for order in self:
            for shipment in order.freight_shipment_ids.filtered('is_freight'):
                if shipment._freight_required_customer_kinds() and not shipment.freight_docs_due_date:
                    raise UserError(_(
                        "Set the Documents Due By date on %(shipment)s before sending the quotation.",
                        shipment=shipment.name))
        order_shipments = self.freight_shipment_ids.filtered('is_freight')
        order_shipments._freight_sync_docs_note()
        return super().action_quotation_send()

    def _prepare_invoice(self):
        """Propagate the linked freight shipment onto generated customer invoices."""
        vals = super()._prepare_invoice()
        if self.freight_shipment_ids:
            vals['freight_shipment_id'] = self.freight_shipment_ids[:1].id
        return vals


class SaleOrderLine(models.Model):
    """Mark the note line that lists the documents required from the customer."""
    _inherit = 'sale.order.line'

    freight_docs_note = fields.Boolean(string="Freight Documents Note", copy=False)
