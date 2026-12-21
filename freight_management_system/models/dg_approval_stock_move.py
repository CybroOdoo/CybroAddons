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
from odoo.tools import float_compare

from .freight_access import can_maintain_dg

DG_BYPASS = 'freight_dg_review_ok'
DG_STATES = [
    ('not_required', "Not required"),
    ('to_review', "To review"),
    ('approved', "Approved"),
    ('rejected', "Rejected"),
]
# what makes a line the dangerous good it is: a change to any of these sends an approved line back to review
DG_FACT_FIELDS = (
    'product_id', 'freight_commodity_id', 'product_uom_qty', 'uom_id', 'freight_package_type_id',
    'freight_cargo_type', 'freight_un_number', 'freight_proper_shipping_name', 'freight_hazard_class',
    'freight_subsidiary_risk_class', 'freight_packing_group', 'freight_flash_point',
    'freight_is_limited_quantity', 'freight_is_excepted_quantity',
)
STATE_FIELDS = ('freight_dg_state', 'freight_dg_reviewed_by', 'freight_dg_reviewed_date', 'freight_dg_review_note',
                'freight_dg_request_upload')


def check_reviewer(env):
    """Only a Document Verifier (or the Head, as for every other dangerous goods decision) reviews the goods."""
    if not can_maintain_dg(env):
        raise AccessError(_("Only a Document Verifier can approve or reject dangerous goods."))


class StockMove(models.Model):
    _inherit = 'stock.move'

    freight_dg_state = fields.Selection(
        DG_STATES, string="DG Review", default='not_required', copy=False, index=True,
        help="Dangerous lines are reviewed by a Document Verifier before the shipment can be quoted or booked.")
    freight_dg_reviewed_by = fields.Many2one('res.users', string="Reviewed By", copy=False)
    freight_dg_reviewed_date = fields.Datetime(string="Reviewed On", copy=False)
    freight_dg_review_note = fields.Text(string="Review Note", copy=False)
    freight_dg_request_upload = fields.Boolean(
        string="Customer Asked For A New File", copy=False,
        help="The line was rejected and the reviewer asks the customer to upload a new file.")

    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(DG_BYPASS):
            vals_list = [{k: v for k, v in vals.items() if k not in STATE_FIELDS} for vals in vals_list]
        moves = super().create(vals_list)
        moves._freight_dg_sync()
        return moves

    def write(self, vals):
        if not self.env.context.get(DG_BYPASS):
            if any(f in vals for f in STATE_FIELDS):
                raise AccessError(_("The dangerous goods review is recorded with the Approve and Reject buttons."))
        reset = self.env['stock.move']
        if any(f in vals for f in DG_FACT_FIELDS):
            reset = self.filtered(lambda m: m.freight_dg_state in ('approved', 'rejected') and m._freight_dg_differs(vals))
        res = super().write(vals)
        if reset:
            reset._freight_dg_reset()
        if any(f in vals for f in ('freight_cargo_type', 'freight_commodity_id', 'product_id', 'freight_sds_attachment',
                                   'freight_sds_filename')):
            self._freight_dg_sync()
        return res

    def _freight_dg_differs(self, vals):
        """Whether the write really changes a dangerous goods fact (the system re-writes some values unchanged)."""
        self.ensure_one()
        for fname in DG_FACT_FIELDS:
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

    def _freight_dg_name(self):
        """How a dangerous line is named to people: the product and its UN number."""
        self.ensure_one()
        return f"{self.product_id.display_name} ({self.freight_un_number})" if self.freight_un_number \
            else self.product_id.display_name

    def _freight_dg_sds_missing(self):
        """The lines without a safety data sheet: their own, or the Safety Data Sheet (SDS) paper of the shipment."""
        return self.filtered(lambda m: not m.freight_sds_attachment and not m.picking_id.freight_dgd_file)

    def _freight_dg_check_sds(self):
        """The goods cannot be approved without their safety data sheet: there is nothing to review."""
        missing = self._freight_dg_sds_missing()
        if missing:
            raise UserError(_(
                "Attach the safety data sheet before approving: %s. Upload it on the line, or as the shipment's "
                "Safety Data Sheet (SDS) document.", ", ".join(missing.mapped(lambda m: m._freight_dg_name()))))

    def _freight_dg_set(self, state, note=False, reviewed=False, request_upload=False):
        """Record a review state (the only way the state fields are written)."""
        self.with_context(**{DG_BYPASS: True}).sudo().write({
            'freight_dg_state': state,
            'freight_dg_reviewed_by': self.env.user.id if reviewed else False,
            'freight_dg_reviewed_date': fields.Datetime.now() if reviewed else False,
            'freight_dg_review_note': note or False,
            'freight_dg_request_upload': bool(request_upload),
        })

    def _freight_dg_reset(self):
        """The facts changed after the review: the line has to be reviewed again."""
        self._freight_dg_set('to_review')
        for picking in self.picking_id:
            lines = self.filtered(lambda m: m.picking_id == picking)
            picking.sudo().message_post(body=_(
                "Dangerous goods changed after the review, so %s must be reviewed again.",
                ", ".join(lines.mapped(lambda m: m._freight_dg_name()))))
        self.picking_id._freight_dg_request_review()

    def _freight_dg_sync(self):
        """Keep the state in step with the cargo type: dangerous lines need a review, normal lines never do."""
        moves = self.filtered(lambda m: m.picking_id.is_freight)
        start = moves.filtered(lambda m: m.freight_cargo_type == 'dangerous' and m.freight_dg_state == 'not_required')
        drop = moves.filtered(lambda m: m.freight_cargo_type != 'dangerous' and m.freight_dg_state != 'not_required')
        if start:
            start._freight_dg_set('to_review')
            start.picking_id._freight_dg_request_review()
        if drop:
            drop._freight_dg_set('not_required')
        (start | drop).picking_id._freight_dg_close_if_done()
        # every dangerous line has the paper of its data sheet (a data sheet that comes with the commodity is its first version)
        for move in moves.filtered(lambda m: m.freight_cargo_type == 'dangerous'):
            self.env['freight.dg.paper']._get(move.picking_id, 'sds', move)._sync()

    # ------------------------------------------------------------------
    def _freight_dg_papers_status(self):
        """``(approved, total)`` of the papers a dangerous line needs: its data sheet and the shipment's papers."""
        self.ensure_one()
        papers = self.picking_id._freight_dg_line_papers(self)
        return len(papers.filtered(lambda p: p.state == 'approved')), len(papers)

    def action_freight_dg_approve(self):
        """Approve the dangerous lines: every paper of a line has to be approved first."""
        check_reviewer(self.env)
        lines = self.filtered(lambda m: m.freight_cargo_type == 'dangerous' and m.freight_dg_state in ('to_review', 'rejected'))
        if not lines:
            raise UserError(_("There is no dangerous line waiting for review."))
        for line in lines:
            done, total = line._freight_dg_papers_status()
            if done < total:
                raise UserError(_(
                    "Approve all papers first (%(done)s of %(total)s approved) for %(line)s.",
                    done=done, total=total, line=line._freight_dg_name()))
        lines._freight_dg_set('approved', reviewed=True)
        for picking in lines.picking_id:
            mine = lines.filtered(lambda m: m.picking_id == picking)
            picking.sudo().message_post(body=_("%(user)s approved the dangerous goods: %(lines)s.",
                                               user=self.env.user.name, lines=", ".join(mine.mapped(lambda m: m._freight_dg_name()))))
        lines.picking_id._freight_dg_close_if_done()
        return True

    def action_freight_dg_reject(self, note, request_upload=True):
        """Reject the dangerous lines; the cargo is unlocked so that the salesperson can correct them."""
        check_reviewer(self.env)
        from .freight_dg_paper import clean_reason
        note = clean_reason(note)
        lines = self.filtered(lambda m: m.freight_cargo_type == 'dangerous' and m.freight_dg_state != 'not_required')
        if not lines:
            raise UserError(_("There is no dangerous line to reject."))
        lines._freight_dg_set('rejected', note=note, reviewed=True, request_upload=request_upload)
        for picking in lines.picking_id:
            mine = lines.filtered(lambda m: m.picking_id == picking)
            picking.sudo().message_post(body=_(
                "%(user)s rejected the dangerous goods %(lines)s: %(note)s",
                user=self.env.user.name, lines=", ".join(mine.mapped(lambda m: m._freight_dg_name())), note=note))
            picking._freight_dg_unlock_for_fix()
        lines.picking_id._freight_dg_close_if_done()
        return True

    def action_freight_dg_undo(self):
        """The person who approved or rejected a line takes the decision back: the line waits for review again."""
        check_reviewer(self.env)
        for line in self:
            if line.freight_dg_state not in ('approved', 'rejected'):
                raise UserError(_("%s has no decision to undo.", line._freight_dg_name()))
            if line.freight_dg_reviewed_by != self.env.user:
                raise UserError(_("Only %s, who decided, can undo it.", line.freight_dg_reviewed_by.name or _("the reviewer")))
            picking = line.picking_id
            if line.freight_dg_state == 'approved' and (picking.freight_sale_id or picking.freight_fully_booked):
                raise UserError(_("The shipment is already quoted or booked: the approval can no longer be undone."))
            was = dict(DG_STATES)[line.freight_dg_state]
            line._freight_dg_set('to_review')
            picking.sudo().message_post(body=_("%(user)s took back the decision on %(line)s (it was %(was)s).",
                                               user=self.env.user.name, line=line._freight_dg_name(), was=was))
            picking._freight_dg_request_review()
        return True

    def action_freight_dg_reject_form(self):
        return self.env['freight.dg.reject.wizard']._open(self)


def start_dg_review(env):
    """Dangerous lines that exist when the review starts: a shipment already booked or ordered went through without
    it, so its lines count as approved; every other line starts in review. Lines already reviewed are left alone."""
    moves = env['stock.move'].search([
        ('picking_id.is_freight', '=', True), ('freight_cargo_type', '=', 'dangerous'), ('state', '!=', 'cancel'),
        ('freight_dg_state', '=', 'not_required')])
    moves = moves.with_context(**{DG_BYPASS: True}).sudo()
    started = moves.filtered(lambda m: m.picking_id.freight_sale_id or m.picking_id.freight_fully_booked)
    started.write({'freight_dg_state': 'approved', 'freight_dg_review_note': env._(
        "Approved when the review step was introduced: the shipment was already under way.")})
    (moves - started).write({'freight_dg_state': 'to_review'})
