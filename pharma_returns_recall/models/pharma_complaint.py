# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
import logging
from datetime import timedelta
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .complaint_stock import (
    DISPOSED_RECALL_DOMAIN, internal_write, is_internal_write, recalled_lots)
from .pharma_recall import DONE_STATES

_logger = logging.getLogger(__name__)

# Set only by the complaint workflow, never by hand.
WORKFLOW_FIELDS = {'recall_id'}


class PharmaComplaint(models.Model):
    """Customer complaint management with pharmacovigilance and deviation links."""
    _name = 'pharma.complaint'
    _description = 'Pharma Customer Complaint'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'received_date desc, id desc'

    name = fields.Char(
        string='Complaint Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Auto-generated sequence number for the customer complaint.',
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Customer',
        required=True,
        index=True,
        ondelete='restrict',
        tracking=True,
        help='Customer or hospital raising the complaint.',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        required=True,
        index=True,
        ondelete='restrict',
        tracking=True,
        help='Pharmaceutical product subject to the complaint.',
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Delivery Order',
        ondelete='set null',
        domain="[('picking_type_id.code', '=', 'outgoing'), ('state', '=', 'done'), ('pharma_fully_returned', '=', False)]",
        tracking=True,
        help='Outgoing delivery order linked to this complaint.',
    )
    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Batch / Lot',
        required=True,
        ondelete='restrict',
        index=True,
        tracking=True,
        domain="[('product_id', '=', product_id)]",
        help='Batch or lot reported by the customer.',
    )
    description = fields.Text(
        string='Complaint Description',
        required=True,
        help='Detailed description of the defect, adverse reaction, or issue reported.',
    )
    received_date = fields.Date(
        default=fields.Date.today,
        required=True,
        index=True,
        tracking=True,
        help='Date on which the complaint was received.',
    )
    received_by_id = fields.Many2one(
        comodel_name='res.users',
        default=lambda self: self.env.user,
        ondelete='set null',
        tracking=True,
        help='Staff member who received or logged the complaint.',
    )
    source = fields.Selection(
        selection=[
            ('email', 'Email'),
            ('phone', 'Phone Call'),
            ('portal', 'Web Portal'),
            ('regulatory', 'Regulatory Authority'),
            ('sales_rep', 'Sales Representative'),
            ('other', 'Other'),
        ],
        string='Complaint Source',
        default='email',
        required=True,
        index=True,
        tracking=True,
        help='Channel through which the customer complaint was received.',
    )
    classification = fields.Selection(
        selection=[
            ('critical', 'Critical'),
            ('major', 'Major'),
            ('minor', 'Minor'),
        ],
        string='Severity Classification',
        default='minor',
        required=True,
        index=True,
        tracking=True,
        help=(
            'Critical (safety risk / contamination), Major (functional flaw), '
            'Minor (cosmetic / packaging).'
        ),
    )
    response_deadline = fields.Date(
        compute='_compute_response_deadline',
        store=True,
        readonly=False,
        index=True,
        tracking=True,
        help='Target date to complete investigation and communicate reply to customer.',
    )
    is_adr = fields.Boolean(
        string='Adverse Drug Reaction (ADR)',
        tracking=True,
        help='Check if the complaint involves an adverse clinical event or drug reaction.',
    )
    adr_notes = fields.Text(
        string='ADR Clinical Details',
        help='Patient symptoms, onset, outcome, and pharmacovigilance details.',
    )
    reply_text = fields.Text(
        string='Customer Reply / Resolution',
        help='Official explanation and resolution communicated to the customer.',
    )
    reply_date = fields.Date(
        string='Reply Sent Date',
        readonly=True,
        copy=False,
        tracking=True,
        help='Date on which the response was dispatched to the customer.',
    )
    state = fields.Selection(
        selection=[
            ('new', 'New – to review'),
            ('in_review', 'In Review'),
            ('reply_sent', 'Reply Sent'),
            ('closed', 'Closed'),
        ],
        string='Status',
        default='new',
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help='Lifecycle processing stage of the complaint.',
    )
    closure_justification = fields.Text(
        help='Required justification when closing the complaint.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company managing this customer complaint record.',
    )
    recall_id = fields.Many2one(
        comodel_name='pharma.recall',
        readonly=True,
        copy=False,
        index=True,
        ondelete='set null',
        tracking=True,
        help='Recall raised because of repeated complaints on this product.',
    )
    allowed_product_ids = fields.Many2many(
        comodel_name='product.product',
        compute='_compute_allowed_delivery_items',
        string='Allowed Delivery Products',
    )
    allowed_lot_ids = fields.Many2many(
        comodel_name='stock.lot',
        compute='_compute_allowed_delivery_items',
        string='Allowed Delivery Lots',
    )

    @api.depends('picking_id', 'product_id')
    def _compute_allowed_delivery_items(self):
        """Compute products and lots present on the selected delivery order."""
        for rec in self:
            if not rec.picking_id:
                rec.allowed_product_ids = self.env['product.product']
                rec.allowed_lot_ids = self.env['stock.lot']
                continue
            rec.allowed_product_ids = rec.picking_id.move_ids.mapped('product_id')
            move_lines = rec.picking_id.move_line_ids.filtered(
                lambda sml: sml.lot_id
                and (not rec.product_id or sml.product_id == rec.product_id)
            )
            rec.allowed_lot_ids = move_lines.mapped('lot_id')

    @api.onchange('picking_id')
    def _onchange_picking_id(self):
        """Auto-select customer and filter product/lots from the delivery order."""
        if not self.picking_id:
            return
        self.partner_id = self.picking_id.partner_id
        picking_products = self.picking_id.move_ids.mapped('product_id')
        if len(picking_products) == 1:
            self.product_id = picking_products
        elif self.product_id not in picking_products:
            self.product_id = False
        picking_lots = self.picking_id.move_line_ids.filtered(
            lambda sml: sml.lot_id
            and (not self.product_id or sml.product_id == self.product_id)
        ).mapped('lot_id')
        if len(picking_lots) == 1:
            self.lot_id = picking_lots
        elif self.lot_id not in picking_lots:
            self.lot_id = False
        return self._pharma_recalled_warning(
            'lot_id' if self.lot_id in recalled_lots(self.env)
            and not self.picking_id.pharma_in_recall else 'picking_id')

    def _pharma_recalled_target(self):
        """The recalled batch, else the recalled delivery, of this complaint."""
        if self.lot_id and self.lot_id in recalled_lots(self.env):
            return self.lot_id
        if self.picking_id:
            self.picking_id.invalidate_recordset(['pharma_in_recall'])
        if self.picking_id and self.picking_id.pharma_in_recall:
            return self.picking_id
        return False

    def _pharma_recalled_message(self):
        """Return a warning message explaining that the target batch/delivery is already recalled."""
        target = self._pharma_recalled_target()
        recall = self.env['pharma.recall.batch'].sudo().search([
            ('lot_id', 'in', (target if target._name == 'stock.lot'
                              else target.move_line_ids.lot_id).ids),
        ] + DISPOSED_RECALL_DOMAIN, limit=1).recall_id
        return self.env._(
            "%(target)s has already been recalled (%(recall)s) and its stock sent to "
            "disposal: no complaint is needed for it.",
            target=target.display_name, recall=recall.name)

    def _pharma_recalled_warning(self, field):
        """Alert shown when a recalled delivery or batch is picked; the
        selection is cleared."""
        if self.recall_id or not self._pharma_recalled_target():
            return None
        message = self._pharma_recalled_message()
        if field == 'picking_id':
            self.update({'picking_id': False, 'partner_id': False,
                         'product_id': False, 'lot_id': False})
        else:
            self[field] = False
        return {'warning': {'title': self.env._("Already recalled"), 'message': message}}

    @api.onchange('lot_id')
    def _onchange_lot_id_recalled(self):
        """Warn and clear lot_id if the selected batch has already been recalled."""
        return self._pharma_recalled_warning('lot_id')

    @api.onchange('product_id')
    def _onchange_product_id(self):
        """Clear selected lot if it does not belong to the chosen product."""
        if self.product_id and self.lot_id and self.lot_id.product_id != self.product_id:
            self.lot_id = False

    @api.constrains('received_date')
    def _check_received_date(self):
        """Ensure complaint received date is not in the future."""
        today = fields.Date.today()
        for rec in self:
            if rec.received_date and rec.received_date > today:
                raise ValidationError(self.env._("Complaint received date cannot be in the future."))

    @api.constrains('product_id', 'lot_id')
    def _check_product_lot_match(self):
        """Ensure selected batch / lot belongs to the selected product."""
        for rec in self:
            if rec.product_id and rec.lot_id and rec.lot_id.product_id != rec.product_id:
                raise ValidationError(self.env._(
                    "Batch / Lot %(lot)s does not belong to Product %(product)s.",
                    lot=rec.lot_id.display_name,
                    product=rec.product_id.display_name,
                ))

    @api.constrains('picking_id', 'partner_id', 'product_id', 'lot_id')
    def _check_delivery_consistency(self):
        """Validate customer, product, and lot against the selected delivery order."""
        for rec in self:
            picking = rec.picking_id
            if not picking:
                continue
            if picking.picking_type_id.code != 'outgoing' or picking.state != 'done':
                raise ValidationError(self.env._(
                    "Delivery Order %s must be a completed outgoing delivery.",
                    picking.display_name,
                ))
            if picking.partner_id and rec.partner_id and rec.partner_id != picking.partner_id:
                raise ValidationError(self.env._(
                    "Customer %(customer)s does not match Delivery Order %(order)s partner (%(partner)s).",
                    customer=rec.partner_id.display_name,
                    order=picking.display_name,
                    partner=picking.partner_id.display_name,
                ))
            picking_products = picking.move_ids.mapped('product_id')
            if rec.product_id and rec.product_id not in picking_products:
                raise ValidationError(self.env._(
                    "Product %(product)s was not dispatched on Delivery Order %(order)s.",
                    product=rec.product_id.display_name,
                    order=picking.display_name,
                ))
            if not rec.recall_id and rec._pharma_recalled_target():
                raise ValidationError(rec._pharma_recalled_message())
            picking_lots = picking.move_line_ids.mapped('lot_id')
            if rec.lot_id and rec.lot_id not in picking_lots:
                raise ValidationError(self.env._(
                    "Batch / Lot %(lot)s was not dispatched on Delivery Order %(order)s.",
                    lot=rec.lot_id.display_name,
                    order=picking.display_name,
                ))

    @api.depends('received_date', 'classification', 'company_id')
    def _compute_response_deadline(self):
        """Compute the regulatory response deadline according to severity classification."""
        for rec in self:
            if not rec.received_date:
                rec.response_deadline = False
                continue
            company = rec.company_id or self.env.company
            if rec.classification == 'critical':
                days = company.pharma_complaint_critical_days or 1
            elif rec.classification == 'major':
                days = company.pharma_complaint_major_days or 7
            else:
                days = company.pharma_complaint_minor_days or 15
            rec.response_deadline = rec.received_date + timedelta(days=days)


    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequence, send customer acknowledgement email, and dispatch PV alert if ADR."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.complaint') or 'New'
        records = super().create(vals_list)
        ack_template = self.env.ref(
            'pharma_returns_recall.mail_template_complaint_acknowledgement',
            raise_if_not_found=False,
        )
        for rec in records:
            if ack_template and rec.partner_id.email:
                try:
                    rec.message_post_with_source(
                        ack_template,
                        subtype_xmlid='mail.mt_comment',
                        partner_ids=rec.partner_id.ids,
                    )
                except Exception:  # pylint: disable=broad-exception-caught
                    _logger.warning(
                        "Failed to send acknowledgement email for complaint %s",
                        rec.name,
                        exc_info=True,
                    )
            if rec.is_adr:
                rec._notify_pharmacovigilance()
        return records

    def write(self, vals):
        """Monitor ADR changes to trigger PV alerts; workflow fields are set
        by the workflow only."""
        if WORKFLOW_FIELDS & set(vals) and not is_internal_write():
            raise UserError(self.env._(
                "The stock processing and recall of a complaint "
                "are set by its workflow buttons."))
        res = super().write(vals)
        if vals.get('is_adr'):
            for rec in self:
                rec._notify_pharmacovigilance()
        return res

    def _notify_pharmacovigilance(self):
        """Notify the designated Pharmacovigilance responsible about an ADR complaint."""
        self.ensure_one()
        pv_user = self.company_id.pharma_pv_user_id
        if not pv_user:
            return
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if activity_type:
            self.activity_schedule(
                activity_type_id=activity_type.id,
                user_id=pv_user.id,
                summary=self.env._(
                    'URGENT: Adverse Drug Reaction (ADR) on Complaint %s', self.name
                ),
                note=self.env._(
                    'Complaint %(complaint)s for product %(product)s has been flagged as an Adverse Drug '
                    'Reaction (ADR). Please review clinical details immediately.',
                    complaint=self.name,
                    product=self.product_id.display_name,
                ),
            )
        self.message_post(
            body=self.env._(
                'Adverse Drug Reaction (ADR) notification dispatched to '
                'Pharmacovigilance Officer %s.',
                pv_user.name,
            ),
            partner_ids=[pv_user.partner_id.id],
        )

    def action_investigate(self):
        """Move status from New – to review to In Review."""
        for rec in self:
            if rec.state != 'new':
                raise UserError(self.env._("Only New complaints can be moved to In Review."))
            if not rec.partner_id or not rec.product_id:
                raise UserError(self.env._(
                    "Please link Customer and Product before moving to In Review."
                ))
            rec.state = 'in_review'
        self._pharma_create_severity_recall()

    def _dispatch_reply_email(self):
        """Send and record the official reply email to the customer."""
        self.ensure_one()
        reply_template = self.env.ref(
            'pharma_returns_recall.mail_template_complaint_reply',
            raise_if_not_found=False,
        )
        if reply_template and self.partner_id.email:
            try:
                self.message_post_with_source(
                    reply_template,
                    subtype_xmlid='mail.mt_comment',
                    partner_ids=self.partner_id.ids,
                )
            except Exception:  # pylint: disable=broad-exception-caught
                _logger.warning(
                    "Failed to send reply email for complaint %s",
                    self.name,
                    exc_info=True,
                )
        if not self.reply_date:
            self.reply_date = fields.Date.today()

    def action_send_reply(self):
        """Record customer reply communication, queue email, and update state."""
        for rec in self:
            if rec.state == 'new':
                raise UserError(self.env._(
                    "Complaint %s must be reviewed (Start Review) before sending a reply.",
                    rec.name,
                ))
            if rec.state == 'closed':
                raise UserError(self.env._("Cannot send a reply on a closed complaint."))
            if not rec.reply_text:
                raise UserError(self.env._(
                    "Enter the Customer Reply / Resolution text before marking reply sent."
                ))
            rec._dispatch_reply_email()
            rec.state = 'reply_sent'
            rec.message_post(body=self.env._(
                "Official response recorded and dispatched to customer."
            ))

    def action_close(self):
        """Close complaint, enforcing regulatory closure gate and recording reply email."""
        for rec in self:
            if rec.state == 'new':
                raise UserError(self.env._(
                    "Complaint %s must be reviewed (Start Review) before it can be closed.",
                    rec.name,
                ))
            if rec.state == 'closed':
                raise UserError(self.env._("Complaint %s is already closed.", rec.name))
            if rec.recall_id and rec.recall_id.state not in DONE_STATES:
                raise UserError(self.env._(
                    "Complaint %(complaint)s cannot be closed while its linked recall "
                    "%(recall)s is still open.",
                    complaint=rec.name,
                    recall=rec.recall_id.name,
                ))
            if not rec.reply_text:
                raise ValidationError(self.env._(
                    "A complaint reply must be recorded before closure."
                ))
            if not (rec.closure_justification and rec.closure_justification.strip()):
                raise ValidationError(self.env._(
                    "Closure Gate: Complaint %s cannot be closed without an explicit "
                    "Closure Justification.",
                    rec.name,
                ))
            if not rec.reply_date:
                rec._dispatch_reply_email()
            rec.state = 'closed'
            rec.message_post(body=self.env._(
                "Complaint formally closed by %s.", self.env.user.name
            ))

    def action_view_recall(self):
        """Open the linked recall record form view."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Recall'),
            'res_model': 'pharma.recall',
            'res_id': self.recall_id.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Severity-based recall creation (Major / Critical)
    # ------------------------------------------------------------------
    def _pharma_create_severity_recall(self):
        """Automatically create a draft recall for Major (Class II) or Critical
        (Class I) complaints; Minor complaints do not raise a recall."""
        Recall = self.env['pharma.recall'].sudo()
        severity_to_class = {'critical': 'class_1', 'major': 'class_2'}
        for rec in self:
            if rec.recall_id:
                if rec.lot_id and rec.recall_id.state == 'draft' \
                        and rec.lot_id not in rec.recall_id.batch_ids.lot_id:
                    rec.recall_id.sudo().write({
                        'batch_ids': [(0, 0, {'lot_id': rec.lot_id.id})],
                    })
                rec._pharma_hold_critical_lot()
                continue
            recall_class = severity_to_class.get(rec.classification)
            if not recall_class:
                continue
            severity_label = dict(rec._fields['classification'].selection).get(
                rec.classification, rec.classification)
            existing = Recall.search([
                ('company_id', '=', rec.company_id.id),
                ('state', 'not in', DONE_STATES),
                ('batch_ids.lot_id', '=', rec.lot_id.id),
            ], order='id desc', limit=1) if rec.lot_id else Recall
            if existing:
                with internal_write():
                    rec.recall_id = existing
                if recall_class == 'class_1' and existing.recall_class != 'class_1':
                    existing.recall_class = 'class_1'
                existing.message_post(body=self.env._(
                    "Linked %(severity)s complaint %(ref)s to this open recall.",
                    severity=severity_label, ref=rec.name))
                rec.message_post(body=self.env._(
                    "Linked to existing open recall %(recall)s for batch %(lot)s.",
                    recall=existing.name, lot=rec.lot_id.display_name))
                rec._pharma_hold_critical_lot()
                continue
            vals = rec._pharma_recall_vals(recall_class)
            recall = Recall.create(vals)
            with internal_write():
                rec.recall_id = recall
            recall.message_post(body=self.env._(
                "Raised automatically from %(severity)s complaint %(ref)s.",
                severity=severity_label, ref=rec.name))
            rec.message_post(body=self.env._(
                "Linked to recall %(recall)s raised automatically for %(severity)s severity.",
                recall=recall.name, severity=severity_label))
            rec._pharma_hold_critical_lot()

    def _pharma_hold_critical_lot(self):
        """Critical complaint: its batch goes On Hold on the linked recall
        while the complaint and the batch are investigated."""
        self.ensure_one()
        if self.classification == 'critical' and self.lot_id and self.recall_id:
            self.recall_id.sudo()._pharma_hold_batches(
                self.env._("critical complaint %s is being investigated", self.name),
                lots=self.lot_id)

    def _pharma_recall_vals(self, recall_class):
        """Draft recall values for a Major/Critical complaint."""
        self.ensure_one()
        severity_label = dict(self._fields['classification'].selection).get(
            self.classification, self.classification)
        vals = {
            'company_id': self.company_id.id,
            'recall_class': recall_class,
            'cause': False,
            'reason': self.env._(
                "Customer complaint %(ref)s (%(severity)s): %(desc)s",
                ref=self.name, severity=severity_label, desc=self.description or ''),
        }
        if self.lot_id:
            vals['batch_ids'] = [(0, 0, {'lot_id': self.lot_id.id})]
        return vals
