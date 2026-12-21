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

from .freight_dg import DG_MANAGER_GROUP
from .freight_dg_paper import SHIPMENT_PAPERS

ACTIVITY_KEY = "Review the dangerous goods"
STATUS = [('none', "No dangerous goods"), ('pending', "To review"), ('rejected', "Rejected"), ('approved', "Approved")]


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    freight_dg_approval_status = fields.Selection(
        STATUS, string="DG Approval", compute='_compute_freight_dg_approval', store=True, index=True,
        help="Approved when every dangerous cargo line has been approved by a Document Verifier.")
    freight_dg_review_text = fields.Char(compute='_compute_freight_dg_approval')

    @api.depends('move_ids.state', 'move_ids.freight_cargo_type', 'move_ids.freight_dg_state')
    def _compute_freight_dg_approval(self):
        for picking in self:
            lines = picking._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
            states = lines.mapped('freight_dg_state')
            if not lines:
                status = 'none'
            elif 'rejected' in states:
                status = 'rejected'
            elif all(s == 'approved' for s in states):
                status = 'approved'
            else:
                status = 'pending'
            picking.freight_dg_approval_status = status
            picking.freight_dg_review_text = _(
                "%(done)s of %(total)s dangerous line(s) approved",
                done=states.count('approved'), total=len(lines)) if lines else False

    # ------------------------------------------------------------------
    def _freight_dg_waiting(self):
        """The dangerous lines that are not approved yet."""
        self.ensure_one()
        return self._freight_cargo_moves().filtered(
            lambda m: m.freight_cargo_type == 'dangerous' and m.freight_dg_state != 'approved')

    def _freight_dg_check_approved(self, doing):
        """Raise while a dangerous line waits for approval: ``doing`` says what could not be done."""
        for picking in self.filtered('is_freight'):
            waiting = picking._freight_dg_waiting()
            if waiting:
                raise UserError(_(
                    "You cannot %(doing)s yet: the dangerous goods need the approval of a Document Verifier first "
                    "(%(lines)s).", doing=doing, lines=", ".join(
                        f"{m._freight_dg_name()}: {dict(m._fields['freight_dg_state'].selection)[m.freight_dg_state]}"
                        for m in waiting)))

    def action_freight_create_customer_quote(self):
        self._freight_dg_check_approved(_("quote the customer"))
        return super().action_freight_create_customer_quote()

    def _freight_set_stage(self, stage):
        if stage not in ('draft', 'quoting'):
            self._freight_dg_check_approved(_("move the shipment on"))
        return super()._freight_set_stage(stage)

    # ------------------------------------------------------------------
    # the papers
    # ------------------------------------------------------------------
    def write(self, vals):
        res = super().write(vals)
        kinds = [kind for kind, (ffile, _fname) in SHIPMENT_PAPERS.items() if ffile in vals]
        if kinds:
            Paper = self.env['freight.dg.paper']
            for picking in self.filtered(lambda p: p.is_freight and p.freight_is_hazardous):
                for kind in kinds:
                    Paper._get(picking, kind)._sync()
        return res

    def _freight_dg_shipment_papers(self):
        """The papers of the shipment itself that the dangerous goods need (the packing paper only by sea...)."""
        self.ensure_one()
        Paper = self.env['freight.dg.paper']
        papers = Paper._get(self, 'dgd')
        for kind, status in (('dgun', self.freight_dgun_status), ('dgpack', self.freight_dgpack_status)):
            if status != 'na':
                papers |= Paper._get(self, kind)
        return papers

    def _freight_dg_line_papers(self, move):
        """Every paper a dangerous line needs approved: the shipment's papers and its own data sheet."""
        self.ensure_one()
        return self._freight_dg_shipment_papers() | self.env['freight.dg.paper']._get(self, 'sds', move)

    def _freight_dg_mirror_check(self, paper):
        """Keep the customer document check of a shipment paper (the data sheet and the packaging certificates) in
        step with the decision: the documents page and the checklist read the check."""
        self.ensure_one()
        if paper.kind not in ('dgd', 'dgun', 'dgpack'):
            return
        Check = self.env['freight.document.check'].sudo()
        vals = {'state': {'approved': 'verified', 'rejected': 'rejected'}.get(paper.state, 'pending'),
                'reason': paper.reason or False,
                'user_id': paper.decided_by_id.id or False, 'date': paper.decided_date or False}
        check = Check.search([('picking_id', '=', self.id), ('kind', '=', paper.kind)], limit=1)
        if paper.state == 'missing' and not check:
            return
        if check:
            check.write(vals)
        else:
            Check.create(dict(vals, picking_id=self.id, kind=paper.kind))

    def _freight_dg_counts(self):
        """``(lines approved, lines, papers approved, papers)`` for the header of the panel."""
        self.ensure_one()
        lines = self._freight_cargo_moves().filtered(lambda m: m.freight_cargo_type == 'dangerous')
        papers = self.env['freight.dg.paper']
        if lines:
            papers = self._freight_dg_shipment_papers()
            for line in lines:
                papers |= self.env['freight.dg.paper']._get(self, 'sds', line)
        return (len(lines.filtered(lambda m: m.freight_dg_state == 'approved')), len(lines),
                len(papers.filtered(lambda p: p.state == 'approved')), len(papers))

    # ------------------------------------------------------------------
    def action_freight_dg_approve(self):
        """Approve every dangerous line of the shipment that waits."""
        for picking in self:
            picking._freight_cargo_moves().action_freight_dg_approve()
        return True

    def action_freight_dg_reject_form(self):
        self.ensure_one()
        return self._freight_cargo_moves().action_freight_dg_reject_form()

    def _freight_dg_unlock_for_fix(self):
        """A rejection opens the cargo again so that the lines can be corrected (saving locks it once more)."""
        for picking in self.filtered('freight_cargo_locked'):
            picking.sudo().write({'freight_cargo_locked': False})
            picking.sudo().message_post(body=_("The cargo is unlocked so that the rejected goods can be corrected."))

    def _freight_dg_reviewers(self):
        group = self.env.ref(DG_MANAGER_GROUP)
        return group.sudo().user_ids.filtered(lambda u: u.active and u.id != self.env.ref('base.user_root').id)

    def _freight_dg_request_review(self):
        """Ask the Document Verifiers for a review (one to-do each, however many lines wait)."""
        reviewers = self._freight_dg_reviewers()
        for picking in self.filtered(lambda p: p.is_freight and p.freight_dg_approval_status != 'approved'):
            picking = picking.sudo()
            for user in reviewers:
                if picking.activity_ids.filtered(lambda a: a.summary == ACTIVITY_KEY and a.user_id == user):
                    continue
                picking.activity_schedule(
                    'mail.mail_activity_data_todo', summary=ACTIVITY_KEY, user_id=user.id,
                    note=_("Approve or reject the dangerous goods of %s.", picking.display_name))

    def _freight_dg_close_if_done(self):
        """Remove the to-dos once no line waits for a review."""
        for picking in self.sudo():
            if not picking.move_ids.filtered(lambda m: m.freight_dg_state == 'to_review'):
                picking.activity_ids.filtered(lambda a: a.summary == ACTIVITY_KEY).unlink()
