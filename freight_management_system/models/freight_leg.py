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
from odoo.exceptions import UserError, ValidationError

from .stock_picking import (
    FREIGHT_MODE_INFO,
    FREIGHT_MODES,
    FREIGHT_STAGES,
    STAGE_ORDER,
    freight_same_place,
)

# a leg is one mode of transport: "intermodal" is the chain, not a leg
LEG_MODES = [m for m in FREIGHT_MODES if m[0] != 'intermodal']
# stages from which the shipment may still take new legs
LEG_EDITABLE_STAGES = ('draft', 'quoting', 'booked', 'confirmed')
# fields whose change must refresh the shipment (stage, carrier, ETA, tracking)
LEG_SYNC_FIELDS = {'stage', 'carrier_id', 'tracking_ref', 'planned_end', 'sequence', 'picking_id'}

_BOOKED = STAGE_ORDER.index('booked')
_CONFIRMED = STAGE_ORDER.index('confirmed')
_IN_TRANSIT = STAGE_ORDER.index('in_transit')
_OUT_FOR_DELIVERY = STAGE_ORDER.index('out_for_delivery')
_PICKED_UP = STAGE_ORDER.index('picked_up')


class FreightLeg(models.Model):
    """One leg of an intermodal shipment: its own mode, carrier, quotes, stage and tracking."""
    _name = 'freight.leg'
    _description = "Freight Shipment Leg"
    _order = 'picking_id, sequence, id'

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, index=True,
                                 ondelete='cascade', domain=[('is_freight', '=', True)])
    company_id = fields.Many2one(related='picking_id.company_id', store=True)
    currency_id = fields.Many2one(related='picking_id.currency_id')
    sequence = fields.Integer(default=10, help="Order of the legs, from pickup to delivery.")
    name = fields.Char(compute='_compute_name')
    reference = fields.Char(string="Leg Reference", readonly=True, copy=False, index=True,
                            help="Unique number of the leg (LEG/0001), given when it is created.")
    mode = fields.Selection(LEG_MODES, string="Mode", default='ftl', required=True)
    carrier_id = fields.Many2one('res.partner', string="Carrier", copy=False,
                                 domain=[('is_freight_carrier', '=', True)])
    tracking_ref = fields.Char(string="Reference", copy=False,
                               help="The carrier's number for this leg (PRO, Bill of Lading, Air Waybill...).")
    ref_label = fields.Char(compute='_compute_ref_label')
    origin_place = fields.Char(string="Origin", help="Where the leg starts: a port, terminal or town.")
    origin_id = fields.Many2one('res.partner', string="Origin Partner",
                                help="Who is at the origin: the shipper, terminal, depot...")
    dest_place = fields.Char(string="Destination", help="Where the leg ends: a port, terminal or town.")
    dest_id = fields.Many2one('res.partner', string="Destination Partner",
                              help="Who is at the destination: the terminal, depot, consignee...")
    route = fields.Char(compute='_compute_route', store=True)
    same_place_warning = fields.Char(compute='_compute_same_place_warning')
    planned_start = fields.Datetime(string="Planned Start")
    planned_end = fields.Datetime(string="Planned Arrival")
    date_start = fields.Datetime(string="Started On", copy=False, readonly=True)
    date_end = fields.Datetime(string="Arrived On", copy=False, readonly=True)
    stage = fields.Selection(FREIGHT_STAGES, string="Status", default='draft', required=True, copy=False,
                             index=True)
    is_current = fields.Boolean(compute='_compute_is_current')

    quote_ids = fields.One2many('purchase.order', 'freight_leg_id', string="Carrier Quotes")
    quote_count = fields.Integer(compute='_compute_quotes')
    booked_quote_id = fields.Many2one('purchase.order', compute='_compute_quotes', string="Booked Quote")
    selected_quote_id = fields.Many2one(
        'purchase.order', string="Selected Quote", copy=False, ondelete='set null',
        domain="[('freight_leg_id', '=', id)]",
        help="The carrier quote of this leg offered to the customer. It is booked once the customer accepts.")
    cost = fields.Monetary(compute='_compute_cost', store=True, string="Leg Cost", groups='account.group_account_invoice',
                           help="What the booked carrier quote of this leg costs us.")

    @api.depends('sequence', 'picking_id.freight_leg_ids')
    def _compute_name(self):
        for leg in self:
            legs = leg.picking_id.freight_leg_ids
            position = (legs.ids.index(leg._origin.id) + 1) if leg._origin.id in legs.ids else len(legs) + 1
            leg.name = _("Leg %s", position)

    @api.depends('mode')
    def _compute_ref_label(self):
        for leg in self:
            leg.ref_label = str((FREIGHT_MODE_INFO.get(leg.mode) or FREIGHT_MODE_INFO['ftl'])['ref'])

    @api.depends('origin_place', 'dest_place', 'origin_id.city', 'origin_id.name', 'dest_id.city', 'dest_id.name')
    def _compute_route(self):
        for leg in self:
            # the place when there is one, else the town of the partner
            origin = leg.origin_place or leg.origin_id.city or leg.origin_id.name
            dest = leg.dest_place or leg.dest_id.city or leg.dest_id.name
            leg.route = f"{origin or '?'} → {dest or '?'}" if (origin or dest) else False

    @api.depends('origin_place', 'dest_place', 'origin_id.city', 'origin_id.name', 'dest_id.city', 'dest_id.name')
    def _compute_same_place_warning(self):
        """A warning (never an error) when a leg starts and ends in the same place."""
        for leg in self:
            origin = leg.origin_place or leg.origin_id.city or leg.origin_id.name
            dest = leg.dest_place or leg.dest_id.city or leg.dest_id.name
            leg.same_place_warning = _(
                "%s starts and ends in the same place (%s). Check the origin and destination.",
                leg.name, origin) if freight_same_place(leg.origin_id, origin, leg.dest_id, dest) else False

    @api.depends('picking_id.freight_leg_ids.stage')
    def _compute_is_current(self):
        for leg in self:
            leg.is_current = leg == leg.picking_id._freight_current_leg()

    @api.depends('quote_ids.state', 'picking_id.freight_quote_ids.state', 'picking_id.freight_quote_ids.freight_leg_id')
    def _compute_quotes(self):
        for leg in self:
            quotes = leg.quote_ids.filtered(lambda q: q.state != 'cancel')
            leg.quote_count = len(quotes)
            # a carrier booked for the whole shipment (a quote without a leg) covers this leg too
            through = leg.picking_id.freight_quote_ids.filtered(lambda q: not q.freight_leg_id and q.state == 'purchase')
            leg.booked_quote_id = quotes.filtered(lambda q: q.state == 'purchase')[:1] or through[:1]

    @api.depends('quote_ids.state', 'quote_ids.freight_amount_company')
    def _compute_cost(self):
        for leg in self:
            leg.cost = sum(leg.quote_ids.filtered(lambda q: q.state == 'purchase').mapped('freight_amount_company'))

    @api.depends('picking_id.name', 'mode', 'name')
    def _compute_display_name(self):
        modes = dict(LEG_MODES)
        for leg in self:
            leg.display_name = f"{leg.picking_id.name or ''} · {leg.name} ({modes.get(leg.mode, '')})"

    # ------------------------------------------------------------------
    # constraints
    # ------------------------------------------------------------------
    @api.constrains('picking_id')
    def _check_picking_intermodal(self):
        for leg in self:
            if leg.picking_id.freight_mode != 'intermodal':
                raise ValidationError(_("Legs can only be added to an intermodal shipment."))

    @api.constrains('planned_start', 'planned_end')
    def _check_planned_dates(self):
        for leg in self:
            if leg.planned_start and leg.planned_end and leg.planned_end < leg.planned_start:
                raise ValidationError(_("%s cannot arrive before it starts.", leg.name))

    # ------------------------------------------------------------------
    # create / write / unlink
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Give a new leg its reference, sequence and starting point (where the previous leg ended)."""
        next_sequence, last_dest, last_place = {}, {}, {}
        for vals in vals_list:
            if not vals.get('reference'):
                vals['reference'] = self.env['ir.sequence'].next_by_code('freight.leg') or '/'
            picking = self.env['stock.picking'].browse(vals.get('picking_id'))
            if picking and picking.freight_stage not in LEG_EDITABLE_STAGES:
                raise UserError(_("Legs cannot be added once the cargo is on its way."))
            if picking and picking.id not in next_sequence:
                last = picking.freight_leg_ids[-1:]
                next_sequence[picking.id] = (last.sequence + 10) if last else 10
                last_dest[picking.id] = last.dest_id.id or (False if last else picking.pickup_partner_id.id)
                last_place[picking.id] = last.dest_place
            if picking:
                if 'sequence' not in vals:
                    vals['sequence'] = next_sequence[picking.id]
                    next_sequence[picking.id] += 10
                # a leg starts where the previous one ended (the first one at the pickup address)
                if 'origin_id' not in vals and last_dest[picking.id]:
                    vals['origin_id'] = last_dest[picking.id]
                if 'origin_place' not in vals and last_place[picking.id]:
                    vals['origin_place'] = last_place[picking.id]
                last_dest[picking.id] = vals.get('dest_id') or False
                last_place[picking.id] = vals.get('dest_place') or False
        legs = super().create(vals_list)
        legs.picking_id._freight_sync_from_legs()
        legs.picking_id._freight_resync_docs()  # a leg's mode decides the transport paper
        return legs

    def write(self, vals):
        """Check a stage change, stamp the dates and refresh the shipment that follows its legs."""
        if 'stage' in vals:
            new_index = STAGE_ORDER.index(vals['stage'])
            for leg in self:
                leg._check_stage_change(vals['stage'], vals.get('carrier_id', leg.carrier_id.id))
                if new_index >= _PICKED_UP and leg.stage != vals['stage']:
                    leg.picking_id._freight_check_before_pickup() if STAGE_ORDER.index(leg.picking_id.freight_stage) < _PICKED_UP else None
            return self._write_with_stage(vals)
        res = super().write(vals)
        if LEG_SYNC_FIELDS & vals.keys():
            self.picking_id._freight_sync_from_legs()
        if {'mode', 'origin_id', 'dest_id'} & vals.keys():
            self.picking_id._freight_resync_docs()
        return res

    def _write_with_stage(self, vals):
        """Stamp the start / arrival dates, write, refresh the shipment and log the move."""
        now = fields.Datetime.now()
        new = STAGE_ORDER.index(vals['stage'])
        for leg in self:
            leg_vals = dict(vals)
            if new >= _PICKED_UP and not leg.date_start:
                leg_vals['date_start'] = now
            if vals['stage'] == 'delivered' and not leg.date_end:
                leg_vals['date_end'] = now
            changed = leg.stage != vals['stage']
            super(FreightLeg, leg).write(leg_vals)
            if changed:
                label = dict(FREIGHT_STAGES)[vals['stage']]
                leg.picking_id.message_post(body=_(
                    "%(leg)s (%(carrier)s): %(status)s", leg=leg.name,
                    carrier=leg.carrier_id.name or _("no carrier"), status=label))
        self.picking_id._freight_sync_from_legs()
        return True

    def _check_stage_change(self, stage, carrier_id):
        self.ensure_one()
        if stage == self.stage:
            return
        picking = self.picking_id
        if picking.state in ('done', 'cancel'):
            raise UserError(_("The shipment is closed; its legs can no longer change."))
        new, current = STAGE_ORDER.index(stage), STAGE_ORDER.index(self.stage)
        if new < current:
            raise UserError(_("%s cannot go back to %s.", self.name, dict(FREIGHT_STAGES)[stage]))
        if new >= _BOOKED and not carrier_id:
            raise UserError(_("Book a carrier for %s first.", self.name))
        if new >= _BOOKED:
            picking._freight_check_cargo()
        if new >= _CONFIRMED and not self.env.context.get('freight_skip_stage_check'):
            picking._freight_check_accepted(_("confirming the carrier or dispatching"))
        if not self.env.context.get('freight_carrier_report'):
            # the export papers are due before the first leg goes on its way, the import papers before the last
            # leg is delivered
            legs = picking.freight_leg_ids
            if new >= _IN_TRANSIT and current < _IN_TRANSIT and self == picking._freight_border_leg():
                picking._freight_check_customs('export')
            if new >= _OUT_FOR_DELIVERY and current < _OUT_FOR_DELIVERY and self == legs[-1:]:
                picking._freight_check_customs('import')
        if new >= _IN_TRANSIT and current < _IN_TRANSIT and not (
                self.env.su and (self.env.context.get('install_mode') or self.env.context.get('freight_skip_stage_check'))):
            # the transport document of this leg's own mode (the road leg's receipt, the air leg's waybill)
            picking._freight_check_transport_doc(self.mode, self.name)
        if new >= _PICKED_UP and self._previous_legs_pending():
            raise UserError(_("%(leg)s cannot start before %(previous)s has arrived.",
                              leg=self.name, previous=self._previous_legs_pending()[:1].name))
        if stage == 'delivered' and self == picking.freight_leg_ids[-1:] and not picking.move_ids:
            raise UserError(_("Add cargo before marking the last leg delivered."))

    def _previous_legs_pending(self):
        """Legs before this one that have not arrived yet."""
        self.ensure_one()
        legs = self.picking_id.freight_leg_ids
        before = legs[:legs.ids.index(self.id)] if self.id in legs.ids else legs
        return before.filtered(lambda line: line.stage != 'delivered')

    def unlink(self):
        """Delete legs that are not booked yet, and refresh the shipment."""
        for leg in self:
            if leg.stage not in ('draft', 'quoting') or leg.booked_quote_id:
                raise UserError(_("%s is already booked and cannot be deleted.", leg.name))
        pickings = self.picking_id
        self.quote_ids.filtered(lambda q: q.state in ('draft', 'sent')).button_cancel()
        res = super().unlink()
        pickings._freight_sync_from_legs()
        pickings._freight_resync_docs()
        return res

    # ------------------------------------------------------------------
    # stage moves
    # ------------------------------------------------------------------
    def _freight_next_stage(self):
        """The stage after this one ("out for delivery" only exists on the last leg)."""
        self.ensure_one()
        is_last = self == self.picking_id.freight_leg_ids[-1:]
        for stage in STAGE_ORDER[STAGE_ORDER.index(self.stage) + 1:]:
            if stage == 'quoting' or (stage == 'out_for_delivery' and not is_last):
                continue
            return stage
        return False

    def action_set_stage(self, stage):
        """Move the leg to the given stage."""
        for leg in self:
            leg.write({'stage': stage})
        return True

    def action_advance(self):
        """Move each leg to its next stage."""
        for leg in self:
            stage = leg._freight_next_stage()
            if not stage:
                raise UserError(_("%s has already arrived.", leg.name))
            leg.write({'stage': stage})
        return True

    # ------------------------------------------------------------------
    # quotes
    # ------------------------------------------------------------------
    def action_choose_carriers(self):
        """Open the carrier selection for this leg."""
        self.ensure_one()
        return self.env['freight.quote.request.wizard']._open(self.picking_id, leg=self)

    def action_request_quotes(self):
        """One RFQ per eligible carrier not asked yet for this leg."""
        self.ensure_one()
        orders = self.picking_id._freight_request_quotes(self)
        if not orders:
            raise UserError(_("No eligible carrier is left to ask for %s. Use Choose Carriers to pick others.",
                              self.name))
        return self.action_view_quotes()

    def action_view_quotes(self):
        """Open the quotes of this leg."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Quotes · %s", self.display_name),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'views': [(self.env.ref('freight_management_system.view_freight_quote_list').id, 'list'), (False, 'form')],
            'domain': [('freight_leg_id', '=', self.id)],
            'context': {'default_freight_shipment_id': self.picking_id.id, 'default_freight_leg_id': self.id,
                        'create': True},
        }
