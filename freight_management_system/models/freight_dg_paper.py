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
from odoo.exceptions import AccessError, UserError

from .dg_approval_stock_move import check_reviewer

PAPER_STATES = [
    ('missing', "Missing"), ('uploaded', "Uploaded (to verify)"), ('approved', "Approved"), ('rejected', "Rejected")]
PAPER_KINDS = [
    ('dgd', "Safety Data Sheet (SDS)"), ('dgun', "UN Packaging Certificate"),
    ('dgpack', "Container Packing Certificate"), ('sds', "Safety data sheet")]
# the shipment's papers: kind -> (file field, filename field)
SHIPMENT_PAPERS = {
    'dgd': ('freight_dgd_file', 'freight_dgd_filename'),
    'dgun': ('freight_dgun_file', 'freight_dgun_filename'),
    'dgpack': ('freight_dgpack_file', 'freight_dgpack_filename'),
}
PAPER_HELP = {
    'dgd': "The shipper's dangerous goods declaration with the safety data sheet.",
    'dgun': "The certificate of the UN-approved packaging.",
    'dgpack': "The container packing certificate (sea shipments).",
    'sds': "The safety data sheet (SDS) of the product, with all of its sections.",
}
REASON_MIN, REASON_MAX = 10, 1000
DECISION_FIELDS = ('state', 'reason', 'decided_by_id', 'decided_date', 'request_new_file')
PAPER_BYPASS = 'freight_dg_paper_ok'


def clean_reason(reason):
    """The reason of a rejection: required, 10 to 1000 characters."""
    reason = (reason or '').strip()
    if len(reason) < REASON_MIN:
        raise UserError(_("Say why it is rejected: at least %s characters, the customer will see this.", REASON_MIN))
    if len(reason) > REASON_MAX:
        raise UserError(_("The reason is too long: %s characters at most.", REASON_MAX))
    return reason


class FreightDgPaper(models.Model):
    _name = 'freight.dg.paper'
    _description = "Dangerous Goods Paper"
    _order = 'picking_id, kind, move_id, id'

    picking_id = fields.Many2one('stock.picking', string="Shipment", required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='picking_id.company_id', store=True, index=True)
    kind = fields.Selection(PAPER_KINDS, required=True, index=True)
    move_id = fields.Many2one('stock.move', string="Line", ondelete='cascade', index=True,
                              help="The dangerous line a data sheet belongs to.")
    state = fields.Selection(PAPER_STATES, default='missing', required=True, index=True, readonly=True)
    reason = fields.Text(string="Reason Given", readonly=True, help="Why the current file was rejected.")
    request_new_file = fields.Boolean(string="Ask For A New File", readonly=True)
    decided_by_id = fields.Many2one('res.users', string="Decided By", readonly=True)
    decided_date = fields.Datetime(string="Decided On", readonly=True)
    version_ids = fields.One2many('freight.dg.paper.version', 'paper_id', string="Versions")
    label = fields.Char(compute='_compute_label')

    @api.depends('kind', 'move_id')
    def _compute_label(self):
        names = dict(PAPER_KINDS)
        for paper in self:
            paper.label = names[paper.kind] if paper.kind != 'sds' else _(
                "Safety data sheet · %s", paper.move_id._freight_dg_name() if paper.move_id else '')

    # ------------------------------------------------------------------
    # who may write the decision
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(PAPER_BYPASS):
            vals_list = [{k: v for k, v in vals.items() if k not in DECISION_FIELDS} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get(PAPER_BYPASS) and any(f in vals for f in DECISION_FIELDS):
            raise AccessError(_("A paper is approved or rejected with the Approve and Reject buttons."))
        return super().write(vals)

    def _set(self, **vals):
        return self.with_context(**{PAPER_BYPASS: True}).sudo().write(vals)

    # ------------------------------------------------------------------
    # finding and recording
    # ------------------------------------------------------------------
    @api.model
    def _get(self, picking, kind, move=None, create=True):
        """The paper of a kind (of a line, for a data sheet) on a shipment."""
        paper = self.sudo().search([('picking_id', '=', picking.id), ('kind', '=', kind),
                                    ('move_id', '=', move.id if move else False)], limit=1)
        if not paper and create:
            paper = self.with_context(**{PAPER_BYPASS: True}).sudo().create({
                'picking_id': picking.id, 'kind': kind, 'move_id': move.id if move else False})
        return paper

    def _file(self):
        """The file the shipment (or line) holds now: ``(filename, base64 bytes)``."""
        self.ensure_one()
        if self.kind == 'sds':
            return self.move_id.freight_sds_filename, self.move_id.freight_sds_attachment
        ffile, fname = SHIPMENT_PAPERS[self.kind]
        return self.picking_id[fname], self.picking_id[ffile]

    def _sync(self):
        """Bring the paper in step with the file the shipment holds (a new file is a new version)."""
        self.ensure_one()
        filename, data = self._file()
        if not data:
            if self.state != 'missing':
                self._set(state='missing', reason=False, request_new_file=False, decided_by_id=False,
                          decided_date=False)
            return
        last = self.version_ids[:1]
        if last and last.filename == (filename or '') and last.file == data:
            return  # the same file written again
        customer = self.env.context.get('freight_dg_source') == 'customer'
        self.env['freight.dg.paper.version'].sudo().create({
            'paper_id': self.id, 'filename': filename or self.label, 'file': data,
            'source': 'customer' if customer else 'staff',
            'uploaded_by_id': False if customer else self.env.user.id})
        # a new file is to be verified again; the reason given for the old one stays with its version
        self._set(state='uploaded', reason=False, request_new_file=False, decided_by_id=False, decided_date=False)
        self.picking_id._freight_dg_mirror_check(self)

    # ------------------------------------------------------------------
    # decisions
    # ------------------------------------------------------------------
    def _check_decidable(self):
        check_reviewer(self.env)
        for paper in self:
            if paper.state == 'missing' or not paper.version_ids:
                raise UserError(_("%s has no file to review.", paper.label))

    def action_approve(self):
        self._check_decidable()
        now, user = fields.Datetime.now(), self.env.user
        for paper in self:
            if paper.state == 'approved':
                continue
            paper._set(state='approved', reason=False, request_new_file=False, decided_by_id=user.id, decided_date=now)
            paper.version_ids[:1].sudo()._set_decision('approved', False, user, now)
            paper.picking_id._freight_dg_mirror_check(paper)
            paper.picking_id.sudo().message_post(body=_("%(user)s approved %(doc)s.", user=user.name, doc=paper.label))
        return True

    def action_reject(self, reason, request_new_file=True):
        check_reviewer(self.env)
        reason = clean_reason(reason)
        self._check_decidable()
        now, user = fields.Datetime.now(), self.env.user
        for paper in self:
            if paper.state == 'approved':
                raise UserError(_("%s is approved: undo the approval first.", paper.label))
            paper._set(state='rejected', reason=reason, request_new_file=bool(request_new_file),
                       decided_by_id=user.id, decided_date=now)
            paper.version_ids[:1].sudo()._set_decision('rejected', reason, user, now)
            paper.picking_id._freight_dg_mirror_check(paper)
            paper.picking_id.sudo().message_post(body=_(
                "%(user)s rejected %(doc)s: %(reason)s", user=user.name, doc=paper.label, reason=reason))
        return True

    def action_undo(self):
        """The person who decided takes the decision back: the paper waits for review again."""
        check_reviewer(self.env)
        for paper in self:
            if paper.state not in ('approved', 'rejected'):
                raise UserError(_("%s has no decision to undo.", paper.label))
            if paper.decided_by_id != self.env.user:
                raise UserError(_("Only %s, who decided, can undo it.", paper.decided_by_id.name))
            if paper.state == 'approved':
                lines = paper._lines().filtered(lambda m: m.freight_dg_state == 'approved')
                if lines:
                    raise UserError(_("Undo the approval of %s first: it is approved.",
                                      ", ".join(lines.mapped(lambda m: m._freight_dg_name()))))
            previous = paper.state
            paper._set(state='uploaded', reason=False, request_new_file=False, decided_by_id=False,
                       decided_date=False)
            paper.version_ids[:1].sudo()._set_decision('uploaded', False, False, False)
            paper.picking_id._freight_dg_mirror_check(paper)
            paper.picking_id.sudo().message_post(body=_(
                "%(user)s took back the decision on %(doc)s (it was %(was)s).",
                user=self.env.user.name, doc=paper.label, was=dict(PAPER_STATES)[previous]))
        return True

    def _lines(self):
        """The dangerous lines this paper counts for."""
        self.ensure_one()
        if self.kind == 'sds':
            return self.move_id
        return self.picking_id._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')


class FreightDgPaperVersion(models.Model):
    """One file sent for a paper, with what was decided about it (never overwritten)."""
    _name = 'freight.dg.paper.version'
    _description = "Dangerous Goods Paper Version"
    _order = 'id desc'

    paper_id = fields.Many2one('freight.dg.paper', required=True, index=True, ondelete='cascade')
    filename = fields.Char(required=True)
    file = fields.Binary(attachment=True, required=True)
    source = fields.Selection([('staff', "Our team"), ('customer', "The customer, via the link")], required=True)
    uploaded_by_id = fields.Many2one('res.users', string="Uploaded By")
    state = fields.Selection([('uploaded', "Uploaded (to verify)"), ('approved', "Approved"),
                              ('rejected', "Rejected")], default='uploaded', required=True)
    reason = fields.Text()
    decided_by_id = fields.Many2one('res.users')
    decided_date = fields.Datetime()

    def _set_decision(self, state, reason, user, date):
        self.write({'state': state, 'reason': reason or False, 'decided_by_id': user.id if user else False,
                    'decided_date': date or False})
