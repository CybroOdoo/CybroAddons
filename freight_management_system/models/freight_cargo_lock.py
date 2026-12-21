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

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import LazyTranslate, float_compare

_lt = LazyTranslate(__name__)

# a change of one of these on a cargo line is a change of the cargo
CARGO_LOCKED_FIELDS = (
    'product_id', 'product_uom_qty', 'uom_id', 'freight_commodity_id', 'freight_package_type_id',
    'freight_weight', 'freight_volume', 'freight_measured',
    'freight_cargo_type', 'freight_un_number', 'freight_proper_shipping_name', 'freight_hazard_class',
    'freight_subsidiary_risk_class', 'freight_packing_group', 'freight_flash_point',
    'freight_is_limited_quantity', 'freight_is_excepted_quantity',
)
# what the change log of an unlock shows: field, label, unit
CARGO_LOG_FIELDS = (
    ('product_id', _lt("Commodity"), ''), ('product_uom_qty', _lt("Quantity"), ''),
    ('freight_package_type_id', _lt("Packages"), ''), ('freight_weight', _lt("Weight"), 'kg'),
    ('freight_volume', _lt("Volume"), 'm³'), ('freight_cargo_type', _lt("Cargo type"), ''),
    ('freight_un_number', _lt("UN number"), ''), ('freight_hazard_class', _lt("Hazard class"), ''),
    ('freight_packing_group', _lt("Packing group"), ''), ('freight_flash_point', _lt("Flash point"), '°C'),
)
BYPASS = 'freight_cargo_edit_ok'  # context key of the system's own, approved cargo writes


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    freight_cargo_locked = fields.Boolean(string="Cargo Locked", copy=False, readonly=True, tracking=True)
    freight_cargo_locked_by = fields.Many2one('res.users', string="Locked By", copy=False, readonly=True)
    freight_cargo_locked_date = fields.Datetime(string="Locked On", copy=False, readonly=True)
    freight_cargo_changed = fields.Boolean(
        string="Cargo Changed After Quotes", copy=False, readonly=True,
        help="The cargo changed after carrier quotes or the customer quotation were made.")
    freight_cargo_unlock_ids = fields.One2many('freight.cargo.unlock.request', 'picking_id', string="Unlock Requests")
    freight_cargo_pending_id = fields.Many2one(
        'freight.cargo.unlock.request', string="Pending Unlock Request", compute='_compute_freight_cargo_unlock')
    freight_cargo_open_id = fields.Many2one(
        'freight.cargo.unlock.request', string="Open Unlock", compute='_compute_freight_cargo_unlock',
        help="The approved request whose edit has not been saved yet.")
    freight_cargo_hard_stop = fields.Boolean(compute='_compute_freight_cargo_unlock')
    freight_cargo_is_manager = fields.Boolean(compute='_compute_freight_cargo_unlock')

    @api.depends('freight_cargo_unlock_ids.state', 'freight_cargo_unlock_ids.relock_date',
                 'freight_cargo_unlock_ids.scope', 'freight_sale_id.state',
                 'freight_quote_ids.state')
    @api.depends_context('uid')
    def _compute_freight_cargo_unlock(self):
        manager = self.env.user.has_group('sales_team.group_sale_manager')
        for picking in self:
            requests = picking.freight_cargo_unlock_ids
            requests = requests.filtered(lambda r: r.scope == 'cargo')
            picking.freight_cargo_pending_id = requests.filtered(lambda r: r.state == 'pending')[:1]
            picking.freight_cargo_open_id = requests.filtered(
                lambda r: r.state == 'approved' and not r.relock_date).sorted('id', reverse=True)[:1]
            picking.freight_cargo_hard_stop = picking._freight_cargo_hard_stop()
            picking.freight_cargo_is_manager = manager

    def _freight_cargo_hard_stop(self):
        """The customer confirmed the order or a carrier is booked: the cargo is what they agreed to."""
        self.ensure_one()
        order = self.sudo().freight_sale_id
        return bool((order and order.state in ('sale', 'done'))
                    or self.sudo().freight_quote_ids.filtered(lambda q: q.state == 'purchase'))

    # ------------------------------------------------------------------
    # lock and unlock
    # ------------------------------------------------------------------
    def _freight_lock_cargo(self):
        """Lock the cargo (nothing happens when it already is)."""
        now = fields.Datetime.now()
        for picking in self.filtered(lambda p: p.is_freight and not p.freight_cargo_locked):
            picking.sudo().write({
                'freight_cargo_locked': True, 'freight_cargo_locked_by': self.env.user.id,
                'freight_cargo_locked_date': now})

    def action_freight_lock_cargo(self):
        """Lock the cargo again after an approved edit (the console does this when the cargo is saved)."""
        self.ensure_one()
        self._freight_relock_cargo()
        return True

    def _freight_cargo_check_requestable(self, direct=False):
        """Raise unless an unlock of the cargo can be asked for (or, ``direct``, done) now."""
        self._freight_check_requestable('cargo', direct)

    def _freight_check_requestable(self, scope, direct=False):
        """Raise unless an unlock of the cargo or the route can be asked for (or, ``direct``, done) now."""
        self.ensure_one()
        what = _("cargo") if scope == 'cargo' else _("route")
        if self.state in ('done', 'cancel'):
            raise UserError(_("The shipment is closed: its %s can no longer change.", what))
        if not self[f'freight_{scope}_locked']:
            raise UserError(_("The %(what)s of %(name)s is not locked.", what=what, name=self.name))
        if self._freight_cargo_hard_stop():
            raise UserError(_("Cancel the confirmed order/booking before changing the %s.", what))
        if self[f'freight_{scope}_pending_id']:
            raise UserError(_("%s already has a pending unlock request.", self.name))

    def _freight_scope_snapshot(self, scope):
        return self._freight_cargo_snapshot() if scope == 'cargo' else self._freight_route_snapshot()

    def _freight_scope_change_log(self, scope, before):
        return self._freight_cargo_change_log(before, None if scope == 'cargo' else self._freight_route_snapshot())

    def _freight_scope_unlock(self, scope):
        """Open the cargo or the route for one edit."""
        self.ensure_one()
        self.sudo().write({f'freight_{scope}_locked': False, f'freight_{scope}_locked_by': False,
                           f'freight_{scope}_locked_date': False})

    def _freight_relock_scope(self, scope, expired=False):
        return self._freight_relock_cargo(expired) if scope == 'cargo' else self._freight_relock_route(expired)

    def _freight_unlock_form(self, scope, mode='request'):
        """The form to request an unlock (a manager can also unlock now), or to reject the pending request."""
        self.ensure_one()
        what = _("cargo") if scope == 'cargo' else _("route")
        pending = self[f'freight_{scope}_pending_id']
        if mode == 'reject':
            if not self.env.user.has_group('sales_team.group_sale_manager'):
                raise AccessError(_("Only a Sales Manager can approve or reject an unlock of the cargo or the route."))
            if not pending:
                raise UserError(_("There is no pending unlock request."))
        else:
            self._freight_check_requestable(scope)
        return {
            'type': 'ir.actions.act_window',
            'name': _("Reject the unlock") if mode == 'reject' else _("Unlock the %s", what),
            'res_model': 'freight.cargo.unlock.wizard', 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_picking_id': self.id, 'default_mode': 'reject' if mode == 'reject' else 'request',
                        'default_request_id': pending.id, 'default_scope': scope},
        }

    def action_freight_cargo_unlock_form(self, mode='request'):
        """The form to request an unlock of the cargo, or to reject the pending request."""
        return self._freight_unlock_form('cargo', mode)

    def action_freight_cargo_request_form(self):
        self.ensure_one()
        return self.action_freight_cargo_unlock_form('request')

    def action_freight_cargo_reject_form(self):
        self.ensure_one()
        return self.action_freight_cargo_unlock_form('reject')

    def action_freight_cargo_approve(self):
        self.ensure_one()
        self.freight_cargo_pending_id.action_approve()
        return True

    def _freight_relock_cargo(self, expired=False):
        """Lock the cargo and, after an approved unlock, write down what was changed."""
        self.ensure_one()
        request = self.freight_cargo_open_id
        if request:
            request._finish(expired=expired)
        self._freight_lock_cargo()

    # ------------------------------------------------------------------
    # what the unlock request and the change log read
    # ------------------------------------------------------------------
    def _freight_cargo_snapshot(self):
        """The cargo lines as the change log compares them: ``{move id: {label: text}}``."""
        self.ensure_one()
        snapshot = {}
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel'):
            values = {}
            for fname, label, unit in CARGO_LOG_FIELDS:
                value = move[fname]
                if isinstance(value, models.BaseModel):
                    text = value.display_name or ''
                elif isinstance(value, float):
                    text = f"{value:,.2f}".rstrip('0').rstrip('.')
                elif fname == 'freight_cargo_type':
                    text = dict(move._fields[fname]._description_selection(self.env)).get(value, '') if value else ''
                else:
                    text = str(value) if value else ''
                values[str(label)] = f"{text} {unit}".strip() if text else ''
            snapshot[str(move.id)] = {'name': move.product_id.display_name or '', 'values': values,
                                      'editor': (move.write_uid or move.create_uid).name or ''}
        return snapshot

    def _freight_cargo_change_log(self, before, after=None):
        """Old → new lines for the chatter, and the people who edited."""
        self.ensure_one()
        after = after if after is not None else self._freight_cargo_snapshot()
        lines, editors = [], set()
        for move_id, new in after.items():
            old = before.get(move_id)
            if not old:
                lines.append(Markup("<li>%s</li>") % _("Added: %s", new['name']))
                editors.add(new['editor'])
                continue
            changes = [Markup("%s: %s → %s") % (label, old['values'].get(label) or "—", text or "—")
                       for label, text in new['values'].items() if old['values'].get(label, '') != text]
            if changes:
                lines.append(Markup("<li><b>%s</b>: %s</li>") % (new['name'], Markup("; ").join(changes)))
                editors.add(new['editor'])
        for move_id, old in before.items():
            if move_id not in after:
                lines.append(Markup("<li>%s</li>") % _("Removed: %s", old['name']))
        return lines, sorted(e for e in editors if e)

    def _freight_cargo_guard(self):
        """Refuse a change of the cargo lines while the cargo is locked."""
        if self.env.context.get(BYPASS):
            return
        locked = self.filtered(lambda p: p.is_freight and p.freight_cargo_locked and p.state != 'cancel')
        if locked:
            raise UserError(_(
                "The cargo of %s is locked. Ask the sales manager to approve an unlock before changing it.",
                ", ".join(locked.mapped('name'))))

    def unlink(self):
        return super(StockPicking, self.with_context(**{BYPASS: True})).unlink()


class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.model_create_multi
    def create(self, vals_list):
        pickings = self.env['stock.picking'].browse([v['picking_id'] for v in vals_list if v.get('picking_id')])
        pickings._freight_cargo_guard()
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get(BYPASS) and any(f in vals for f in CARGO_LOCKED_FIELDS):
            changed = self.filtered(lambda m: m.picking_id.freight_cargo_locked and m._freight_cargo_differs(vals))
            changed.picking_id._freight_cargo_guard()
        return super().write(vals)

    def unlink(self):
        self.picking_id._freight_cargo_guard()
        return super().unlink()

    def _freight_cargo_differs(self, vals):
        """Whether the write really changes a cargo field (the system re-writes some values unchanged)."""
        self.ensure_one()
        for fname in CARGO_LOCKED_FIELDS:
            if fname not in vals:
                continue
            field = self._fields[fname]
            new = field.convert_to_cache(vals[fname], self)
            old = field.convert_to_cache(self[fname], self)
            if isinstance(new, float) and isinstance(old, float):
                if float_compare(new, old, precision_digits=4):
                    return True
            elif new != old:
                return True
        return False
