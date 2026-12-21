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
from markupsafe import Markup
from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty

from .stock_picking import FREIGHT_MODES

FREIGHT_LEAD_FIELDS = frozenset({
    'freight_mode',
    'freight_direction',
    'freight_origin',
    'freight_destination',
    'freight_origin_place',
    'freight_destination_place',
    'freight_cargo',
})


class CrmLead(models.Model):
    """Freight inquiries are standard CRM leads with a few intake fields."""
    _inherit = 'crm.lead'

    freight_mode = fields.Selection(FREIGHT_MODES, string="Freight Mode", tracking=True)
    freight_direction = fields.Selection(
        [('export', "Export"), ('import', "Import")], string="Direction", tracking=True, copy=False,
        help="Export: the cargo leaves our country. Import: it enters it. It carries over to the shipment.")
    freight_origin = fields.Char(string="From", tracking=True)
    freight_destination = fields.Char(string="To", tracking=True)
    # the place picked from the map search (name, address, country, lat/lon);
    # empty when the route was typed as free text
    freight_origin_place = fields.Json(string="From Place", copy=False)
    freight_destination_place = fields.Json(string="To Place", copy=False)
    freight_cargo = fields.Html(string="What is shipped", sanitize_style=True,
                                help="e.g. 2 pallets of auto parts, 1,200 kg")
    freight_shipment_ids = fields.One2many('stock.picking', 'freight_lead_id', string="Shipments")
    freight_shipment_count = fields.Integer(compute='_compute_freight_shipment_count')

    def _compute_freight_shipment_count(self):
        for lead in self:
            lead.freight_shipment_count = len(lead.freight_shipment_ids)

    def write(self, vals):
        """Lock freight fields once a shipment exists unless syncing from that shipment."""
        if not self.env.context.get('freight_sync_from_shipment') and (FREIGHT_LEAD_FIELDS & vals.keys()):
            if self.filtered('freight_shipment_ids'):
                raise UserError(_("Freight fields are read-only once a shipment is created. Edit them on the shipment instead."))
        return super().write(vals)

    def action_freight_convert_to_shipment(self):
        """Create a shipment pre-filled from the inquiry and open it."""
        self.ensure_one()
        if not self.partner_id and (self.partner_name or self.contact_name or self.email_from):
            self._handle_partner_assignment(create_missing=True)
        customer = self.partner_id
        Picking = self.env['stock.picking'].with_context(freight_shipment=True)
        lines = [Markup("<p>%s</p>") % text for text in (
            self.freight_origin and _("Pickup: %s", self.freight_origin),
            self.freight_destination and _("Delivery: %s", self.freight_destination),
        ) if text]
        if not is_html_empty(self.freight_cargo):
            lines.insert(0, Markup("<p><strong>%s</strong></p>%s") % (_("Cargo:"), self.freight_cargo))
        note = Markup().join(lines)
        Partner = self.env['res.partner']
        pickup = Partner._freight_partner_from_place(self.freight_origin_place)
        delivery = Partner._freight_partner_from_place(self.freight_destination_place)
        shipment = Picking.create({
            'picking_type_id': Picking._get_freight_picking_type().id,
            'owner_id': customer.id if customer else False,
            'pickup_partner_id': pickup.id or False,
            'partner_id': delivery.id or False,
            'freight_mode': self.freight_mode or 'ftl',
            **({'freight_direction': self.freight_direction} if self.freight_direction else {}),
            'freight_lead_id': self.id,
            'origin': self.name,
            'note': note or False,
        })
        if self.type == 'lead':
            self.convert_opportunity(customer)
        return shipment.action_freight_open()

    def action_freight_view_shipments(self):
        """Open the shipments made from this lead."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('freight_management_system.action_freight_shipments')
        action['domain'] = [('freight_lead_id', '=', self.id)]
        if len(self.freight_shipment_ids) == 1:
            return self.freight_shipment_ids.action_freight_open()
        return action
