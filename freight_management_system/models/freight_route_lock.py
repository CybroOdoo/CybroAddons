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

ROUTE_BYPASS = 'freight_route_edit_ok'  # context key of the system's own, approved route writes
# a change of one of these on the shipment is a change of the route
ROUTE_FIELDS = ('pickup_partner_id', 'partner_id', 'freight_mode')
LEG_ROUTE_FIELDS = ('mode', 'origin_place', 'origin_id', 'dest_place', 'dest_id', 'sequence')


def _differs(record, vals, names):
    """Whether the write really changes one of ``names`` (the system re-writes some values unchanged)."""
    record.ensure_one()
    for fname in names:
        if fname in vals:
            field = record._fields[fname]
            if field.convert_to_cache(vals[fname], record) != field.convert_to_cache(record[fname], record):
                return True
    return False


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    freight_route_locked = fields.Boolean(string="Route Locked", copy=False, readonly=True, tracking=True)
    freight_route_locked_by = fields.Many2one('res.users', string="Route Locked By", copy=False, readonly=True)
    freight_route_locked_date = fields.Datetime(string="Route Locked On", copy=False, readonly=True)
    freight_route_pending_id = fields.Many2one(
        'freight.cargo.unlock.request', string="Pending Route Unlock", compute='_compute_freight_route_unlock')
    freight_route_open_id = fields.Many2one(
        'freight.cargo.unlock.request', string="Open Route Unlock", compute='_compute_freight_route_unlock',
        help="The approved request whose edit has not been saved yet.")

    @api.depends('freight_cargo_unlock_ids.state', 'freight_cargo_unlock_ids.relock_date',
                 'freight_cargo_unlock_ids.scope')
    def _compute_freight_route_unlock(self):
        for picking in self:
            requests = picking.freight_cargo_unlock_ids.filtered(lambda r: r.scope == 'route')
            picking.freight_route_pending_id = requests.filtered(lambda r: r.state == 'pending')[:1]
            picking.freight_route_open_id = requests.filtered(
                lambda r: r.state == 'approved' and not r.relock_date).sorted('id', reverse=True)[:1]

    # ------------------------------------------------------------------
    # lock, unlock and the actions of the form
    # ------------------------------------------------------------------
    def _freight_lock_route(self):
        """Lock the route (nothing happens when it already is)."""
        now = fields.Datetime.now()
        for picking in self.filtered(lambda p: p.is_freight and not p.freight_route_locked):
            picking.sudo().write({
                'freight_route_locked': True, 'freight_route_locked_by': self.env.user.id,
                'freight_route_locked_date': now})

    def action_freight_lock_route(self):
        """Lock the route (again after an approved edit, or by hand before the customer is quoted)."""
        self.ensure_one()
        self._freight_relock_route()
        return True

    def _freight_relock_route(self, expired=False):
        """Lock the route and, after an approved unlock, write down what was changed."""
        self.ensure_one()
        request = self.freight_route_open_id
        if request:
            request._finish(expired=expired)
        self._freight_lock_route()

    def action_freight_route_request_form(self):
        self.ensure_one()
        return self._freight_unlock_form('route', 'request')

    def action_freight_route_reject_form(self):
        self.ensure_one()
        return self._freight_unlock_form('route', 'reject')

    def action_freight_route_approve(self):
        self.ensure_one()
        self.freight_route_pending_id.action_approve()
        return True

    # ------------------------------------------------------------------
    # what the change log reads
    # ------------------------------------------------------------------
    def _freight_route_snapshot(self):
        """The route as the change log compares it: ``{key: {name, values, editor}}``."""
        self.ensure_one()
        mode = dict(self._fields['freight_mode']._description_selection(self.env)).get(self.freight_mode, '')
        snapshot = {'route': {
            'name': _("Route"), 'editor': self.write_uid.name or '',
            'values': {str(_("Pickup")): self.pickup_partner_id.display_name or '',
                       str(_("Delivery")): self.partner_id.display_name or '', str(_("Mode")): mode}}}
        modes = dict(self.env['freight.leg']._fields['mode']._description_selection(self.env))
        for leg in self.freight_leg_ids:
            snapshot[f'leg{leg.id}'] = {
                'name': _("Leg %s", leg.sequence), 'editor': (leg.write_uid or leg.create_uid).name or '',
                'values': {str(_("Mode")): modes.get(leg.mode, ''),
                           str(_("From")): leg.origin_place or leg.origin_id.display_name or '',
                           str(_("To")): leg.dest_place or leg.dest_id.display_name or ''}}
        return snapshot

    # ------------------------------------------------------------------
    # enforcement
    # ------------------------------------------------------------------
    def _freight_route_guard(self):
        """Refuse a change of the route while it is locked."""
        if self.env.context.get(ROUTE_BYPASS):
            return
        locked = self.filtered(lambda p: p.is_freight and p.freight_route_locked and p.state != 'cancel')
        if locked:
            raise UserError(_(
                "The route of %s is locked. Ask the sales manager to approve an unlock before changing it.",
                ", ".join(locked.mapped('name'))))

    def write(self, vals):
        if not self.env.context.get(ROUTE_BYPASS) and any(f in vals for f in ROUTE_FIELDS):
            self.filtered(lambda p: p.freight_route_locked and _differs(p, vals, ROUTE_FIELDS))._freight_route_guard()
        return super().write(vals)

    def unlink(self):
        return super(StockPicking, self.with_context(**{ROUTE_BYPASS: True})).unlink()


class FreightLeg(models.Model):
    _inherit = 'freight.leg'

    # adding a leg is allowed while the route is locked; changing or removing one still needs an unlock
    def write(self, vals):
        if not self.env.context.get(ROUTE_BYPASS) and any(f in vals for f in LEG_ROUTE_FIELDS):
            self.filtered(lambda leg: leg.picking_id.freight_route_locked and _differs(leg, vals, LEG_ROUTE_FIELDS)
                          ).picking_id._freight_route_guard()
        return super().write(vals)

    def unlink(self):
        self.picking_id._freight_route_guard()
        return super().unlink()
