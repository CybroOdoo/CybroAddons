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
from datetime import timedelta

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MANAGER_GROUP = 'sales_team.group_sale_manager'
UNLOCK_MINUTES = 30
SCOPES = [('cargo', "Cargo"), ('route', "Route")]
REASONS = [('customer_revised', "Customer revised cargo"), ('data_error', "Data entry error"), ('other', "Other")]


class FreightCargoUnlockRequest(models.Model):
    _name = 'freight.cargo.unlock.request'
    _description = "Cargo Unlock Request"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, index=True, ondelete='cascade',
                                 domain="[('is_freight', '=', True)]")
    scope = fields.Selection(SCOPES, string="Unlock Of", default='cargo', required=True, readonly=True, index=True,
                             help="What the request unlocks: the cargo, or the route (addresses, mode and legs).")
    company_id = fields.Many2one(related='picking_id.company_id', store=True, index=True)
    requested_by = fields.Many2one('res.users', string="Requested By", required=True, readonly=True,
                                   default=lambda self: self.env.user)
    request_date = fields.Datetime(string="Requested On", required=True, readonly=True, default=fields.Datetime.now)
    reason = fields.Selection(REASONS, required=True, readonly=True)
    note = fields.Text(string="Note", required=True, readonly=True)
    state = fields.Selection(
        [('pending', "Pending"), ('approved', "Approved"), ('rejected', "Rejected"), ('expired', "Expired")],
        default='pending', required=True, readonly=True, tracking=True, index=True)
    approved_by = fields.Many2one('res.users', string="Decided By", readonly=True)
    decision_date = fields.Datetime(string="Decided On", readonly=True)
    decision_comment = fields.Text(string="Manager's Comment", readonly=True)
    direct = fields.Boolean(string="Unlocked Directly", readonly=True,
                            help="A manager unlocked the cargo without a request from a salesperson.")
    relock_date = fields.Datetime(string="Locked Again On", readonly=True)
    snapshot = fields.Json(string="Cargo At Approval", readonly=True, copy=False)
    is_manager = fields.Boolean(compute='_compute_is_manager')

    @api.depends_context('uid')
    def _compute_is_manager(self):
        manager = self.env.user.has_group(MANAGER_GROUP)
        for request in self:
            request.is_manager = manager

    @api.constrains('picking_id', 'state')
    def _check_one_pending(self):
        for request in self.filtered(lambda r: r.state == 'pending'):
            if self.search_count([('picking_id', '=', request.picking_id.id), ('state', '=', 'pending'),
                                  ('scope', '=', request.scope), ('id', '!=', request.id)]):
                raise ValidationError(_("%s already has a pending unlock request.", request.picking_id.name))

    # ------------------------------------------------------------------
    # asking
    # ------------------------------------------------------------------
    @api.model
    def _freight_request(self, picking, reason, note, scope='cargo'):
        """A salesperson asks for the cargo (or the route) of ``picking`` to be unlocked."""
        picking._freight_check_requestable(scope)
        if not (note or '').strip():
            raise UserError(_("Say what has to change: the note is required."))
        request = self.create({'picking_id': picking.id, 'reason': reason, 'note': note.strip(), 'scope': scope})
        request._notify_managers()
        return request

    def _what(self):
        """What the request unlocks, as people read it."""
        self.ensure_one()
        return _("cargo") if self.scope == 'cargo' else _("route")

    def _managers(self):
        """The shipment's sales team leader when there is one, else every Sales Manager."""
        self.ensure_one()
        leader = self.picking_id.user_id.sale_team_id.user_id
        if leader and leader != self.requested_by and leader.has_group(MANAGER_GROUP):
            return leader
        group = self.env.ref(MANAGER_GROUP)
        return self.env['res.users'].sudo().search([('all_group_ids', 'in', group.id), ('share', '=', False)])

    def _notify_managers(self):
        self.ensure_one()
        managers = self._managers() - self.requested_by
        reason = dict(self._fields['reason'].selection)[self.reason]
        what = self._what()
        summary = _("Unlock the %(what)s of %(name)s", what=what, name=self.picking_id.name)
        for user in managers:
            self.sudo().activity_schedule('mail.mail_activity_data_todo', user_id=user.id, summary=summary,
                                          note=_("%(who)s asks to change the %(what)s: %(reason)s. %(note)s",
                                                 who=self.requested_by.name, what=what, reason=reason, note=self.note))
        self.picking_id.message_post(
            body=_("%(who)s asked to unlock the %(what)s (%(reason)s): %(note)s",
                   who=self.requested_by.name, what=what, reason=reason, note=self.note),
            partner_ids=managers.partner_id.ids, subtype_xmlid='mail.mt_comment')
        self.sudo().message_post(body=_("Unlock requested by %s.", self.requested_by.name))

    # ------------------------------------------------------------------
    # deciding
    # ------------------------------------------------------------------
    def _check_manager(self):
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(_("Only a Sales Manager can approve or reject an unlock of the cargo or the route."))

    def action_approve(self):
        """Open the cargo for one edit."""
        self._check_manager()
        for request in self:
            request._approve()
        return True

    def _approve(self, comment=''):
        self.ensure_one()
        picking = self.picking_id
        if self.state != 'pending':
            raise UserError(_("Only a pending request can be approved."))
        if picking._freight_cargo_hard_stop():
            raise UserError(_("Cancel the confirmed order/booking before changing the %s.", self._what()))
        self.sudo().write({
            'state': 'approved', 'approved_by': self.env.user.id, 'decision_date': fields.Datetime.now(),
            'decision_comment': (comment or '').strip() or False, 'snapshot': picking._freight_scope_snapshot(self.scope)})
        picking._freight_scope_unlock(self.scope)
        self._close_activities(_("Approved"))
        picking.message_post(
            body=_("%(who)s unlocked the %(what)s. It locks again when it is saved, or after %(min)s minutes.",
                   who=self.env.user.name, what=self._what(), min=UNLOCK_MINUTES),
            partner_ids=self.requested_by.partner_id.ids, subtype_xmlid='mail.mt_comment')

    def action_open_reject(self):
        self.ensure_one()
        return self.picking_id._freight_unlock_form(self.scope, 'reject')

    def action_reject(self, comment=''):
        """Keep the cargo locked and tell the requester why (the comment is required)."""
        self._check_manager()
        comment = (comment or '').strip()
        if not comment:
            raise UserError(_("Say why the unlock is rejected: the comment is required."))
        for request in self:
            if request.state != 'pending':
                raise UserError(_("Only a pending request can be rejected."))
            request.sudo().write({'state': 'rejected', 'approved_by': self.env.user.id,
                                  'decision_date': fields.Datetime.now(), 'decision_comment': comment})
            request._close_activities(_("Rejected"))
            request.picking_id.message_post(
                body=_("%(who)s rejected the unlock of the %(what)s: %(comment)s",
                       who=self.env.user.name, what=request._what(), comment=comment),
                partner_ids=request.requested_by.partner_id.ids, subtype_xmlid='mail.mt_comment')
        return True

    def _close_activities(self, feedback):
        self.sudo().activity_feedback(['mail.mail_activity_data_todo'], feedback=feedback)

    # ------------------------------------------------------------------
    # locking again, and the change log
    # ------------------------------------------------------------------
    def _finish(self, expired=False):
        """The cargo is locked again: write down who changed what."""
        self.ensure_one()
        picking = self.picking_id
        lines, editors = picking._freight_scope_change_log(self.scope, self.snapshot or {})
        self.sudo().write({'relock_date': fields.Datetime.now(), **({'state': 'expired'} if expired else {})})
        reason = dict(self._fields['reason'].selection)[self.reason]
        head = Markup("<p>%s</p>") % _(
            "The %(what)s is locked again%(how)s. Reason: %(reason)s. Requested by %(req)s, approved by %(app)s, "
            "edited by %(edit)s.",
            what=self._what(), how=_(" (not saved within %s minutes)", UNLOCK_MINUTES) if expired else "",
            reason=reason, req=self.requested_by.name, app=self.approved_by.name or "—",
            edit=", ".join(editors) or _("nobody"))
        body = head + (Markup("<ul>%s</ul>") % Markup("").join(lines) if lines else Markup("<p>%s</p>") % _(
            "Nothing changed."))
        picking.message_post(body=body, subtype_xmlid='mail.mt_note')
        if lines and self.scope == 'cargo' and (picking.sudo().freight_quote_ids.filtered(lambda q: q.state != 'cancel')
                      or picking.sudo().freight_sale_id):
            picking.sudo().freight_cargo_changed = True

    @api.model
    def _cron_expire_unlocks(self):
        """Lock the cargo again when an approved unlock was not used within 30 minutes."""
        limit = fields.Datetime.now() - timedelta(minutes=UNLOCK_MINUTES)
        for request in self.sudo().search([('state', '=', 'approved'), ('relock_date', '=', False),
                                           ('decision_date', '<=', limit)]):
            request.picking_id._freight_relock_scope(request.scope, expired=True)
        return True


class FreightCargoUnlockWizard(models.TransientModel):
    """Ask for the cargo to be unlocked, or (a manager) unlock it or reject a request."""
    _name = 'freight.cargo.unlock.wizard'
    _description = "Cargo Unlock"

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, ondelete='cascade')
    mode = fields.Selection([('request', "Request"), ('reject', "Reject")], default='request', required=True)
    scope = fields.Selection(SCOPES, default='cargo', required=True)
    request_id = fields.Many2one('freight.cargo.unlock.request', string="Request", ondelete='cascade')
    reason = fields.Selection(REASONS, default='customer_revised')
    note = fields.Text(string="Note", help="What has to change in the cargo, and why.")
    comment = fields.Text(string="Comment")
    is_manager = fields.Boolean(compute='_compute_is_manager')

    @api.depends_context('uid')
    def _compute_is_manager(self):
        manager = self.env.user.has_group(MANAGER_GROUP)
        for wizard in self:
            wizard.is_manager = manager

    def action_request(self):
        self.ensure_one()
        self.env['freight.cargo.unlock.request']._freight_request(self.picking_id, self.reason, self.note, self.scope)
        return {'type': 'ir.actions.act_window_close'}

    def action_unlock_now(self):
        """A manager unlocks the cargo directly: still a request, approved at once and logged the same way."""
        self.ensure_one()
        self.env['freight.cargo.unlock.request']._check_manager()
        self.picking_id._freight_check_requestable(self.scope, direct=True)
        if not (self.note or '').strip():
            raise UserError(_("Say what has to change: the note is required."))
        request = self.env['freight.cargo.unlock.request'].create({
            'picking_id': self.picking_id.id, 'reason': self.reason, 'note': self.note.strip(), 'direct': True,
            'scope': self.scope})
        request._approve(comment=_("Unlocked directly by the manager."))
        return {'type': 'ir.actions.act_window_close'}

    def action_reject(self):
        self.ensure_one()
        self.request_id.action_reject(self.comment)
        return {'type': 'ir.actions.act_window_close'}
