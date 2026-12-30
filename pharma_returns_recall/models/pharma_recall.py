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
from contextvars import ContextVar

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.tools import float_compare

from .complaint_stock import (
    DESTRUCTION_METHODS, RECALL_CAUSES, RETENTION_VERDICTS, coa_check_line_vals, coa_check_summary,
    coa_check_verdict, company_warehouse, lot_qty_in, recall_recovery_move,
    move_internal_lot_stock, move_returned_stock, picking_type, recalled_location,
    recalled_location_for_lot, release_location, reserve_sample_issues,
    retention_check_issues, return_lot_from_deliveries, return_to_origin)

_verdict_write = ContextVar('pharma_recall_verdict_write', default=False)

_logger = logging.getLogger(__name__)

QA_GROUP = 'pharmaceutical_base.group_pharma_role_qa'
# Stages in which the recall still runs (stock may still come back).
ACTIVE_STATES = ('under_evaluation', 'initiated', 'recovery', 'qa_decision')
DONE_STATES = ('closed', 'not_required', 'cancelled')
# Stages in which the customer list follows the batches in scope.
SYNC_STATES = ('draft', 'under_evaluation', 'initiated')
# Saleable lot statuses an investigation puts On Hold.
HOLD_FROM_STATUSES = ('released', 'approved')
DEVIATION_CLASS = {'class_1': 'critical', 'class_2': 'major', 'class_3': 'minor'}


class PharmaRecall(models.Model):
    """Pharmaceutical product recall governance."""
    _name = 'pharma.recall'
    _description = 'Pharma Product Recall'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Recall Reference',
        default='New',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
        help='Unique sequence identifier for the product recall operation.',
    )
    reason = fields.Text(
        string='Recall Reason / Justification',
        required=True,
        tracking=True,
        help='Technical or medical rationale for initiating the product recall.',
    )
    recall_class = fields.Selection(
        selection=[
            ('class_1', 'Class I (Life-Threatening / Serious)'),
            ('class_2', 'Class II (Temporary / Medically Reversible)'),
            ('class_3', 'Class III (Unlikely to Cause Adverse Health Consequences)'),
        ],
        string='Recall Classification',
        default='class_2',
        required=True,
        index=True,
        tracking=True,
        help='Regulatory severity classification of the recall.',
    )
    mock_reconciled_percentage = fields.Float(
        string='Recovery (%)',
        digits=(12, 2),
        compute='_compute_mock_reconciled_percentage',
        store=True,
        help='Percentage of delivered quantity accounted for or recovered.',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('under_evaluation', 'Under Evaluation'),
            ('initiated', 'Initiated'),
            ('recovery', 'Recovery'),
            ('qa_decision', 'QA Decision'),
            ('closed', 'Closed'),
            ('not_required', 'Not Required'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        index=True,
        tracking=True,
        help='Draft: batches added. Under Evaluation: the reserve sample is tested '
             '(manufacturing defect). Initiated: batches Recalled, customers notified. '
             'Recovery: returned quantities received and reconciled per customer. '
             'QA Decision: the deviation decides Release (back to the locations it came '
             'from) or Reject '
             '(Disposal). Closed: deviation closed, all quantities accounted for. '
             'Not Required: the tests passed, nothing was recalled. Cancelled: '
             'created by mistake.',
    )
    batch_ids = fields.One2many(
        comodel_name='pharma.recall.batch',
        inverse_name='recall_id',
        string='Batches in Scope',
        copy=True,
        help='Batches and products targeted for recall.',
    )
    customer_ids = fields.One2many(
        comodel_name='pharma.recall.customer',
        inverse_name='recall_id',
        string='Customer Traceability',
        copy=True,
        help='List of customers who received the recalled batches with their recovery progress.',
    )
    deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Linked Deviation',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Quality deviation opened to investigate root cause of this recall.',
    )
    withdrawal_id = fields.Many2one(
        comodel_name='pharma.retention.withdrawal',
        string='Retention Sample Withdrawal',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='Reserve sample withdrawn for testing/investigation.',
    )
    qa_closed_by = fields.Many2one(
        comodel_name='res.users',
        string='QA Closure By',
        readonly=True,
        copy=False,
        ondelete='set null',
        tracking=True,
        help='QA officer who reviewed recovery and signed off on recall closure.',
    )
    qa_closed_on = fields.Datetime(
        string='QA Closure Date',
        readonly=True,
        copy=False,
        tracking=True,
        help='Timestamp of QA sign-off and closure.',
    )
    suggested_batches_note = fields.Text(
        string='Genealogy Suggestions',
        readonly=True,
        copy=False,
        help='Sibling batches sharing common raw material lots identified via batch genealogy.',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
        help='Company conducting the recall operation.',
    )
    cause = fields.Selection(
        selection=RECALL_CAUSES,
        required=False,
        tracking=True,
        help='Manufacturing Defect: the reserve sample is tested against the CoA '
             'first and our own stock of the batch is recalled too; '
             'Other: the batch is recalled, only the recovered goods come in.',
    )
    other_cause = fields.Char(
        string='Specific Cause',
        tracking=True,
        help='What the cause is, when it is Other. Required then.',
    )
    location_dest_id = fields.Many2one(
        comodel_name='stock.location',
        string='Destination Location',
        compute='_compute_location_dest_id',
        store=True,
        readonly=False,
        tracking=True,
        domain="[('usage', '=', 'internal'), ('company_id', 'in', [company_id, False])]",
        help='Recall location: where the recovered stock (and, for a manufacturing '
             'defect, our own stock of the batch) is held until the QA decision. '
             'Proposed from the Recalled Products Location of the settings; '
             'changeable until then.',
    )
    complaint_ids = fields.One2many(
        comodel_name='pharma.complaint',
        inverse_name='recall_id',
        string='Complaints',
        readonly=True,
        help='Customer complaints that raised or joined this recall.',
    )
    complaint_count = fields.Integer(compute='_compute_complaint_count', )
    retention_steps = fields.Text(
        compute='_compute_retention_steps',
        string='Retention Check Steps',
        help='What is still needed before a manufacturing-defect recall moves stock.')
    retention_verdict = fields.Selection(
        selection=RETENTION_VERDICTS,
        string='Retention Check Verdict',
        readonly=True,
        copy=False,
        tracking=True,
        help='QA verdict on the withdrawn reserve sample (manufacturing defect).',
    )
    retention_check_line_ids = fields.One2many(
        comodel_name='pharma.retention.check.line',
        inverse_name='recall_id',
        string='CoA Check',
        help='CoA parameters of the batch re-tested on the withdrawn reserve sample.',
    )
    recover_stock = fields.Boolean(
        tracking=True,
        copy=False,
        help='Stock is brought back from the customers: shows the Recovered Quantity '
             'of every customer. For a manufacturing defect it is offered once the CoA '
             'check of the reserve sample confirmed the defect.',
    )
    deviation_status = fields.Selection(
        related='deviation_id.status', string='Deviation Status')
    deviation_disposition = fields.Selection(
        related='deviation_id.disposition', string='QA Decision')
    customers_notified = fields.Boolean(
        compute='_compute_customers_notified')
    internal_recovery_picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        string='Internal Recall Transfers',
        readonly=True,
        copy=False,
        help='Internal transfers moving on-hand warehouse stock of recalled lots to Recalled Products.',
    )
    return_picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        relation='pharma_recall_return_picking_rel',
        column1='recall_id',
        column2='picking_id',
        string='Customer Return Transfers',
        readonly=True,
        copy=False,
        help='Validated customer returns of the recalled batches recorded on this recall.',
    )
    stock_move_count = fields.Integer(
        string='Stock Moves',
        compute='_compute_recovery_picking_count',
        help='Stock moves of the recall transfers and customer returns.',
    )
    recovery_picking_count = fields.Integer(
        string='Recalled Transfers',
        compute='_compute_recovery_picking_count',
        help='Number of incoming and internal stock transfers created for recalled stock.',
    )
    destroyed = fields.Boolean(
        readonly=True,
        copy=False,
        tracking=True,
        help='True once the rejected recall stock has been destroyed to Inventory Loss.',
    )
    destruction_date = fields.Date(
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_method = fields.Selection(
        selection=DESTRUCTION_METHODS,
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_witness_id = fields.Many2one(
        comodel_name='res.users',
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_certificate = fields.Binary(
        attachment=True,
        readonly=True,
        copy=False,
    )
    destruction_certificate_filename = fields.Char(
        readonly=True,
        copy=False,
    )

    @api.depends('cause', 'company_id', 'batch_ids.lot_id.product_id.storage_category_id')
    def _compute_location_dest_id(self):
        """Location for the recall: the storage-class recalled location if all
        batches share one, else the company's Recalled Products location."""
        for rec in self:
            company = rec.company_id or self.env.company
            lots = rec.batch_ids.lot_id
            if lots:
                locs = {recalled_location_for_lot(self.env, company, lot) for lot in lots}
                if len(locs) == 1:
                    rec.location_dest_id = next(iter(locs))
                    continue
            rec.location_dest_id = company.pharma_recalled_location_id

    @api.depends('customer_ids.notified_date', 'customer_ids.acknowledgement_status')
    def _compute_customers_notified(self):
        """Compute whether all customers on the recall have been notified."""
        for rec in self:
            rec.customers_notified = not rec._pharma_unnotified_customers()

    def _pharma_unnotified_customers(self):
        """Return customer lines that have not been notified and are not already reconciled."""
        self.ensure_one()
        return self.customer_ids.filtered(
            lambda c: not c.notified_date and c.acknowledgement_status != 'already_reconciled')

    @api.depends('cause', 'state', 'withdrawal_id', 'retention_verdict',
                 'retention_check_line_ids.status', 'retention_check_line_ids.lot_id',
                 'batch_ids.withdrawal_id', 'batch_ids.retention_verdict',
                 'batch_ids.lot_id.lot_status', 'batch_ids.lot_id.retention_sample_ids.state',
                 'batch_ids.lot_id.retention_sample_ids.remaining_qty')
    def _compute_retention_steps(self):
        """Compute pending retention sample / CoA check guidance for manufacturing defects."""
        for rec in self:
            issues = rec._pharma_retention_issues() if rec.cause == 'manufacturing_defect' \
                and rec.state in ('draft', 'under_evaluation') else []
            rec.retention_steps = '\n'.join(issues)

    @api.depends('complaint_ids')
    def _compute_complaint_count(self):
        """Compute the number of complaints linked to this recall."""
        for rec in self:
            rec.complaint_count = len(rec.complaint_ids)

    def write(self, vals):
        """Guard retention_verdict and cause modifications during recall lifecycle."""
        if 'retention_verdict' in vals and not _verdict_write.get():
            raise UserError(self.env._(
                "The retention verdict is recorded by the CoA check when Initiate Recall "
                "is clicked."))
        if 'cause' in vals and self.filtered(
                lambda r: r.state != 'draft' and r.cause != vals['cause']):
            raise UserError(self.env._("The cause of a recall is set before it is initiated."))
        if 'location_dest_id' in vals and self.filtered(
                lambda r: r.state in ('qa_decision',) + DONE_STATES
                and r.location_dest_id.id != vals['location_dest_id']):
            raise UserError(self.env._(
                "The recall location cannot change once the recalled stock is in it."))
        if 'recover_stock' in vals and self.filtered(
                lambda r: r.state in ('qa_decision',) + DONE_STATES
                and r.recover_stock != bool(vals['recover_stock'])):
            raise UserError(self.env._(
                "Recover Stock cannot change once the recovery is over."))
        res = super().write(vals)
        if 'batch_ids' in vals:
            self._pharma_sync_customer_list()
        return res

    def _pharma_stock_pickings(self):
        """Every transfer of the recall: customer recoveries, internal moves
        (recall location, release, disposal) and recorded customer returns."""
        return (self.customer_ids.mapped('recovery_picking_id')
                | self.internal_recovery_picking_ids | self.return_picking_ids)

    @api.depends('customer_ids.recovery_picking_id', 'internal_recovery_picking_ids',
                 'return_picking_ids')
    def _compute_recovery_picking_count(self):
        """Count the recall transfers and their stock moves."""
        for rec in self:
            pickings = rec._pharma_stock_pickings()
            rec.recovery_picking_count = len(pickings)
            rec.stock_move_count = len(pickings.move_ids)

    @api.depends(
        'customer_ids.delivered_qty',
        'customer_ids.recovered_qty',
        'customer_ids.unaccounted_qty',
    )
    def _compute_mock_reconciled_percentage(self):
        """Compute reconciliation percentage across customers."""
        for rec in self:
            total_delivered = sum(rec.customer_ids.mapped('delivered_qty'))
            total_recovered = sum(rec.customer_ids.mapped('recovered_qty'))
            if total_delivered > 0:
                rec.mock_reconciled_percentage = min(
                    100.0, (total_recovered / total_delivered) * 100.0
                )
            else:
                rec.mock_reconciled_percentage = 100.0 if rec.customer_ids else 0.0

    @api.constrains('cause', 'other_cause')
    def _check_other_cause(self):
        """Require a description in other_cause when recall cause is 'other'."""
        for rec in self:
            if rec.cause == 'other' and not (rec.other_cause or '').strip():
                raise ValidationError(self.env._(
                    "Describe the specific cause of recall %s (cause Other).", rec.name))

    @api.model_create_multi
    def create(self, vals_list):
        """Assign sequential reference number."""
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.recall') or 'New'
        recalls = super().create(vals_list)
        # Customer traceability is shown from the start, not only at initiation.
        recalls._pharma_sync_customer_list()
        return recalls

    @api.onchange('batch_ids')
    def _onchange_batch_ids_customers(self):
        """Show at once the customers who received the batches in scope."""
        if self.state not in SYNC_STATES:
            return
        lots = self.batch_ids.lot_id
        commands = [(2, line.id) if line._origin else (3, line.id)
                    for line in self.customer_ids
                    if line.lot_id not in lots and line._pharma_untouched()]
        keys = {(c.partner_id.id, c.lot_id.id) for c in self.customer_ids if c.lot_id in lots}
        for key, vals in self._pharma_customer_distribution(lots).items():
            if key not in keys:
                commands.append((0, 0, vals))
        if commands:
            self.customer_ids = commands

    def _pharma_customer_distribution(self, lots):
        """Customer lines for ``lots`` from the delivery history (done deliveries
        to customers), net of returns and of what earlier closed recalls
        reconciled: {(partner id, lot id): line values}."""
        if not lots:
            return {}
        MoveLine = self.env['stock.move.line'].sudo()
        customer_map = {}
        for sml in MoveLine.search([
            ('lot_id', 'in', lots.ids),
            ('state', '=', 'done'),
            ('location_dest_id.usage', '=', 'customer'),
            ('location_id.usage', '!=', 'customer'),
        ]):
            partner = sml.picking_id.partner_id
            if partner:
                key = (partner.id, sml.lot_id.id)
                qty = sml.product_uom_id._compute_quantity(sml.quantity or 0.0, sml.product_id.uom_id)
                customer_map[key] = customer_map.get(key, 0.0) + qty
        if not customer_map:
            return {}

        # Quantities reconciled in earlier closed recalls: recovered, or
        # unaccounted with an explanation.
        prior_reconciled_map = {}
        closed_recall_picking_lots = set()
        for prl in self.env['pharma.recall.customer'].sudo().search([
            ('recall_id.state', '=', 'closed'),
            ('recall_id', 'not in', self.ids),
            ('lot_id', 'in', lots.ids),
        ]):
            key = (prl.partner_id.id, prl.lot_id.id)
            reconciled_amount = prl.recovered_qty or 0.0
            if prl.unaccounted_explanation:
                reconciled_amount += prl.unaccounted_qty or 0.0
            prior_reconciled_map[key] = prior_reconciled_map.get(key, 0.0) + reconciled_amount
            for pick in (prl.recall_id.return_picking_ids | prl.recovery_picking_id):
                closed_recall_picking_lots.add((pick.id, prl.lot_id.id))

        # Done customer returns come off the delivered quantity.
        # Exclude pickings already accounted for in closed prior recalls.
        for prt in MoveLine.search([
            ('lot_id', 'in', lots.ids),
            ('state', '=', 'done'),
            ('location_id.usage', '=', 'customer'),
            ('location_dest_id.usage', '!=', 'customer'),
        ]):
            if (prt.picking_id.id, prt.lot_id.id) in closed_recall_picking_lots:
                continue
            partner = prt.picking_id.partner_id
            key = partner and (partner.id, prt.lot_id.id)
            if key in customer_map:
                qty = prt.product_uom_id._compute_quantity(prt.quantity or 0.0, prt.product_id.uom_id)
                customer_map[key] = max(0.0, customer_map[key] - qty)

        lines = {}
        for (partner_id, lot_id), gross_qty in customer_map.items():
            prior_reconciled = prior_reconciled_map.get((partner_id, lot_id), 0.0)
            net_in_market = max(0.0, gross_qty - prior_reconciled)
            vals = {
                'partner_id': partner_id,
                'lot_id': lot_id,
                'gross_delivered_qty': gross_qty,
                'previously_recovered_qty': prior_reconciled,
                'delivered_qty': net_in_market,
                'acknowledgement_status': 'pending',
                'unaccounted_explanation': False,
            }
            if net_in_market <= 0.0:
                vals.update({
                    'acknowledgement_status': 'already_reconciled',
                    'unaccounted_explanation': self.env._(
                        "Fully accounted for in prior completed recall(s) or return(s) "
                        "(Gross: %(gross)s, Prior Recovered: %(prior)s).",
                        gross=gross_qty, prior=prior_reconciled),
                })
            lines[(partner_id, lot_id)] = vals
        return lines

    def _pharma_sync_customer_list(self):
        """Keep the customer traceability in step with the batches in scope,
        from the moment they are added until the customers are notified:
        customers of a new batch are added, those of a removed batch dropped,
        and quantities of lines not notified yet refreshed."""
        for rec in self.filtered(lambda r: r.state in SYNC_STATES):
            lots = rec.batch_ids.lot_id
            commands = [(2, line.id) for line in rec.customer_ids
                        if line.lot_id not in lots and line._pharma_untouched()]
            existing = {(c.partner_id.id, c.lot_id.id): c for c in rec.customer_ids
                        if c.lot_id in lots}
            added = 0
            for key, vals in rec._pharma_customer_distribution(lots).items():
                line = existing.get(key)
                if not line:
                    commands.append((0, 0, vals))
                    added += 1
                elif line._pharma_untouched():
                    quantities = {f: vals[f] for f in (
                        'gross_delivered_qty', 'previously_recovered_qty', 'delivered_qty')}
                    if line.acknowledgement_status in ('pending', 'already_reconciled'):
                        quantities.update(
                            acknowledgement_status=vals['acknowledgement_status'],
                            unaccounted_explanation=vals['unaccounted_explanation']
                            or (line.unaccounted_explanation
                                if line.acknowledgement_status != 'already_reconciled'
                                else False))
                    if any(line[f] != v for f, v in quantities.items()):
                        commands.append((1, line.id, quantities))
            if commands:
                rec.sudo().write({'customer_ids': commands})
            if added:
                rec.message_post(body=self.env._(
                    "Customer traceability: %d customer line(s) added from the delivery "
                    "history of the batches.", added))

    def _pharma_populate_customer_list(self):
        """Customer list from the delivery history of the batches (run again
        by Initiate Recall: missing customers are added, quantities of lines
        not notified yet refreshed)."""
        self.ensure_one()
        if not self.batch_ids:
            raise UserError(self.env._("Define at least one batch in scope first."))
        self._pharma_sync_customer_list()
        if not self.customer_ids:
            self.message_post(body=self.env._(
                "No done delivery shipments found for the specified batches."))

    def action_suggest_related_batches(self):
        """Use batch genealogy to find sibling batches sharing raw materials."""
        self.ensure_one()
        lots = self.batch_ids.mapped('lot_id')
        if not lots:
            raise UserError(self.env._(
                "Add at least one batch in scope before searching genealogy."
            ))

        # Find raw material lots consumed in producing these lots
        consumed_lots = lots.mapped('consumed_lot_ids')
        if not consumed_lots:
            # Query stock move lines of production if genealogy compute was not run
            mo_lines = self.env['stock.move.line'].search([
                ('lot_id', 'in', lots.ids),
                '|', ('production_id', '!=', False), ('move_id.production_id', '!=', False)
            ])
            productions = (
                mo_lines.mapped('production_id')
                | mo_lines.mapped('move_id.production_id')
            )
            raw_lines = self.env['stock.move.line'].search([
                ('move_id.raw_material_production_id', 'in', productions.ids),
                ('lot_id', '!=', False)
            ])
            consumed_lots = raw_lines.mapped('lot_id')

        if not consumed_lots:
            self.suggested_batches_note = self.env._(
                "No common raw material lots identified for the selected batches."
            )
            return

        # Find other productions consuming these raw material lots
        other_raw_sml = self.env['stock.move.line'].search([
            ('lot_id', 'in', consumed_lots.ids),
            '|', ('production_id', '!=', False), ('move_id.production_id', '!=', False)
        ])
        other_productions = (
            other_raw_sml.mapped('production_id')
            | other_raw_sml.mapped('move_id.production_id')
        )
        sibling_lots = other_productions.mapped('lot_producing_ids') - lots

        if sibling_lots:
            names = ', '.join(f"[{line.name}] {line.product_id.display_name}" for line in sibling_lots)
            self.suggested_batches_note = self.env._(
                "Genealogy Search: The following finished batches share raw material lots (%(consumed)s) "
                "with the recalled batches. QA may review and add them:\n%(siblings)s",
                consumed=', '.join(consumed_lots.mapped('name')), siblings=names
            )
        else:
            self.suggested_batches_note = self.env._(
                "No sibling finished batches found sharing raw materials %s.",
                ', '.join(consumed_lots.mapped('name')),
            )

    # ------------------------------------------------------------------
    # Draft -> Under Evaluation -> Initiated (or Not Required)
    # ------------------------------------------------------------------
    def action_start_evaluation(self):
        """Manufacturing defect: withdraw the reserve sample of the batch and
        load its CoA parameters to re-test (Under Evaluation)."""
        self.ensure_one()
        self._check_pharma_group(QA_GROUP, self.env._(
            "Only QA can start the evaluation of a recall."))
        if self.state != 'draft':
            raise UserError(self.env._("Only a Draft recall can start its evaluation."))
        if self.cause != 'manufacturing_defect':
            raise UserError(self.env._(
                "A reserve sample is checked only for a manufacturing defect: click "
                "Initiate Recall."))
        if not self.batch_ids:
            raise UserError(self.env._(
                "Specify at least one batch in scope before the evaluation."))
        if self.batch_ids.filtered(lambda b: b.lot_id and not b.withdrawal_id):
            self._pharma_withdraw_reserve_sample()
        self.state = 'under_evaluation'
        self._pharma_hold_batches(self.env._(
            "the reserve sample is being tested"))
        self.message_post(body=self.env._(
            "Evaluation started: enter the re-test results of the reserve sample in the "
            "CoA Check, then click Initiate Recall."))
        return True

    def action_withdraw_retention_sample(self):
        """Former button name: the withdrawal now starts the evaluation."""
        return self.action_start_evaluation()

    def action_initiate(self):
        """Initiate product recall: the batches are Recalled (manufacturing
        defect: once the CoA check of the reserve sample confirms it)."""
        self.ensure_one()
        self._check_pharma_group(QA_GROUP, self.env._(
            "Only QA can initiate a product recall."))
        if not self.cause:
            raise UserError(self.env._(
                "Select the Cause of recall %s before initiating.", self.name))
        if self.cause == 'manufacturing_defect':
            if self.state == 'draft':
                raise UserError(self.env._(
                    "Recall %s is for a manufacturing defect: click Start Evaluation and "
                    "check the reserve sample against the CoA first.", self.name))
            if self.state != 'under_evaluation':
                raise UserError(self.env._(
                    "Only a recall Under Evaluation can be initiated."))
            self._pharma_record_coa_verdict()
            if self.retention_verdict == 'not_genuine':
                self.state = 'not_required'
                self._pharma_restore_batch_lot_statuses()
                # Not genuine: anything of the recall already held in the recall
                # location goes back where it came from.
                warehouse = company_warehouse(self.env, self.company_id or self.env.company)
                moved = self._pharma_return_held_stock(
                    picking_type(self.env, warehouse, 'internal'), self.name, warehouse) \
                    if warehouse else self.env['stock.picking']
                self.internal_recovery_picking_ids = [(4, p.id) for p in moved]
                self.message_post(body=self.env._(
                    "Recall not required: the reserve sample passed the CoA check, "
                    "nothing is recalled.%s",
                    self.env._(" Held stock returned to its locations (%s).",
                               ', '.join(moved.mapped('name'))) if moved else ''))
                return True
        elif self.state != 'draft':
            raise UserError(self.env._("Only Draft recalls can be initiated."))
        if not self.batch_ids:
            raise UserError(self.env._(
                "Specify at least one batch in scope before initiating recall."
            ))

        # Customer distribution from the delivery history (adds missing lines).
        self._pharma_populate_customer_list()

        target_batches = self.batch_ids
        if self.cause == 'manufacturing_defect':
            not_genuine_lots = self.batch_ids.filtered(
                lambda b: b.retention_verdict == 'not_genuine'
            ).lot_id
            if not_genuine_lots:
                self.customer_ids.filtered(
                    lambda c: c.lot_id in not_genuine_lots and c._pharma_untouched()
                ).unlink()
                self._pharma_restore_batch_lot_statuses(self.batch_ids.filtered(
                    lambda b: b.retention_verdict == 'not_genuine'))
            target_batches = self.batch_ids.filtered(
                lambda b: b.retention_verdict != 'not_genuine'
            )

        for batch_line in target_batches:
            if batch_line.lot_id.lot_status != 'recalled' and not batch_line.previous_lot_status:
                batch_line.sudo().previous_lot_status = batch_line.lot_id.lot_status
            batch_line.lot_id.sudo().action_recall_lot()
        self.state = 'initiated'
        self.message_post(body=self.env._(
            "PRODUCT RECALL INITIATED: Batches moved to RECALLED status. "
            "Notify the customers."))
        return True

    # ------------------------------------------------------------------
    # Initiated -> Recovery
    # ------------------------------------------------------------------
    def action_send_notifications(self):
        """Dispatch recall communication to affected customers via email."""
        self.ensure_one()
        if self.state != 'initiated':
            raise UserError(self.env._(
                "Notifications are sent while the recall is Initiated."
            ))
        if not self.customer_ids:
            raise UserError(self.env._(
                "Build the Customer Distribution list before sending notifications."
            ))
        now = fields.Datetime.now()
        template = self.env.ref(
            'pharma_returns_recall.mail_template_recall_notification',
            raise_if_not_found=False,
        )

        for cust in self.customer_ids:
            if not cust.notified_date:
                cust.notified_date = now
            if template and cust.partner_id.email:
                try:
                    template.send_mail(cust.id, force_send=True)
                    subject = template._render_field('subject', cust.ids).get(cust.id)
                    body_html = template._render_field('body_html', cust.ids).get(cust.id)
                    self.message_post(
                        subject=subject,
                        body=body_html,
                        subtype_xmlid='mail.mt_note',
                        partner_ids=cust.partner_id.ids,
                    )
                except Exception:  # pylint: disable=broad-exception-caught
                    _logger.warning(
                        "Failed to send recall notification to %s for %s",
                        cust.partner_id.email,
                        self.name,
                        exc_info=True,
                    )

        self.message_post(body=self.env._(
            "Recall notifications dispatched by email to all %d affected customers.",
            len(self.customer_ids),
        ))

    def action_start_recovery(self):
        """Move recall to the Recovery stage once the customers are notified."""
        for rec in self:
            if rec.state != 'initiated':
                raise UserError(self.env._(
                    "Recovery can only be started from the Initiated stage."
                ))
            pending = rec._pharma_unnotified_customers()
            if pending:
                raise UserError(self.env._(
                    "Click Notify Customers first: %s not notified yet.",
                    ', '.join(pending.partner_id.mapped('display_name'))))
            rec.state = 'recovery'

    def _get_recalled_location(self):
        """Return or auto-create the designated Recalled Products stock location."""
        self.ensure_one()
        return recalled_location(self.env, self.company_id or self.env.company)

    def _pharma_recall_location(self, lot=None):
        """Where the recalled stock is held until the QA decision: the
        storage-class recalled location for ``lot`` (under Destination Location
        or the default Recalled Products location)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        if lot:
            return recalled_location_for_lot(
                self.env, company, lot, base_loc=self.location_dest_id or None,
            )
        if self.location_dest_id:
            return self.location_dest_id
        return self._get_recalled_location()

    def _pharma_check_reconciliation(self):
        """Every customer has answered and, when stock is recovered, every
        quantity not recovered is explained."""
        self.ensure_one()
        unacknowledged = self.customer_ids.filtered(lambda c: c.acknowledgement_status == 'pending')
        if unacknowledged:
            raise ValidationError(self.env._(
                "%(count)d customer(s) have not acknowledged the recall notice: "
                "%(names)s. Acknowledge every customer first.",
                count=len(unacknowledged),
                names=', '.join(unacknowledged.partner_id.mapped('display_name'))))
        if self.recover_stock:
            unexplained = self.customer_ids.filtered(
                lambda c: c.unaccounted_qty > 0
                and not (c.unaccounted_explanation and c.unaccounted_explanation.strip())
            )
            if unexplained:
                raise ValidationError(self.env._(
                    "Unaccounted stock remains for customers (%s) without a mandatory "
                    "written explanation. Every discrepancy must be justified.",
                    ', '.join(unexplained.partner_id.mapped('display_name'))))

    # ------------------------------------------------------------------
    # Recovery -> QA Decision
    # ------------------------------------------------------------------
    def action_move_to_recalled_location(self):
        """Recall: move the recovered stock into the recall location (its own
        transfers are not counted again as customer returns)."""
        with recall_recovery_move():
            return self._pharma_move_to_recalled_location()

    def _pharma_move_to_recalled_location(self):
        """Recall: bring the recovered quantities (and, for a manufacturing
        defect, our own stock of the batches) into the recall location, check
        it holds them and open the deviation that decides their fate."""
        for rec in self:
            if rec.state != 'recovery':
                raise UserError(self.env._(
                    "Recall can only be run in the Recovery stage."))
            rec._pharma_check_reconciliation()
            recall_loc = rec._pharma_recall_location()
            if rec.location_dest_id != recall_loc:
                rec.location_dest_id = recall_loc
            company = rec.company_id or self.env.company
            warehouse = company_warehouse(self.env, company)
            if not warehouse:
                raise UserError(self.env._("%s has no warehouse.", company.name))
            env = rec.env
            int_type = picking_type(env, warehouse, 'internal')
            created = self.env['stock.picking']
            used_locs = set()

            # 1. Customer stock: what came back through return transfers is
            # moved from where they put it, the rest from the customer.
            if rec.recover_stock:
                in_type = picking_type(env, warehouse, 'incoming')
                for cust in rec.customer_ids.filtered(
                        lambda c: c.lot_id and not c.recovery_picking_id):
                    cust_recall_loc = rec._pharma_recall_location(cust.lot_id)
                    from_customer = cust.recovered_qty - cust.returned_qty
                    if float_compare(from_customer, 0.0, precision_digits=4) > 0:
                        ret_pickings, all_pickings = return_lot_from_deliveries(
                            env, cust.lot_id, cust.partner_id, from_customer,
                            cust_recall_loc, in_type, rec.name)
                        if ret_pickings:
                            rec.return_picking_ids = [(4, p.id) for p in ret_pickings]
                        cust.recovery_picking_id = all_pickings[:1]
                        created |= all_pickings
                        used_locs.add(cust_recall_loc.display_name)
                    # Returned goods are moved with their customer (also for a
                    # manufacturing defect, before our own stock): on release
                    # they go back to the location they were delivered from.
                    if cust.returned_qty > 0:
                        pickings = move_returned_stock(
                            env, cust, cust_recall_loc, int_type, rec.name)
                        rec.internal_recovery_picking_ids = [(4, p.id) for p in pickings]
                        created |= pickings
                        if pickings:
                            used_locs.add(cust_recall_loc.display_name)

            # 2. Manufacturing defect: our own stock of the genuine batches too.
            lots = rec.batch_ids.filtered(
                lambda b: b.retention_verdict != 'not_genuine'
            ).lot_id
            if rec.cause == 'manufacturing_defect':
                for lot in lots:
                    lot_recall_loc = rec._pharma_recall_location(lot)
                    pickings, _left = move_internal_lot_stock(
                        env, lot, lot_recall_loc, int_type, rec.name)
                    rec.internal_recovery_picking_ids = [(4, p.id) for p in pickings]
                    created |= pickings
                    if pickings:
                        used_locs.add(lot_recall_loc.display_name)
                    outside = lot_qty_in(self.env, lot, lot_recall_loc, inside=False)
                    if float_compare(outside, 0.0, precision_digits=4) > 0:
                        raise UserError(self.env._(
                            "%(qty)s of batch %(lots)s is still outside %(loc)s (reserved on "
                            "a transfer that could not be unreserved). Unreserve it, then "
                            "click Recall again.",
                            qty=outside, lots=lot.name,
                            loc=lot_recall_loc.display_name))
            elif rec.recover_stock:
                expected = sum(rec.customer_ids.mapped('recovered_qty'))
                held = sum(
                    lot_qty_in(self.env, lot, rec._pharma_recall_location(lot))
                    for lot in lots
                )
                if float_compare(held, expected, precision_digits=4) < 0:
                    raise UserError(self.env._(
                        "%(loc)s holds %(held)s of the batches but %(expected)s was "
                        "recovered: receive the returned goods first.",
                        loc=recall_loc.display_name, held=held, expected=expected))

            rec._pharma_open_deviation()
            rec.state = 'qa_decision'
            if created:
                loc_names = ', '.join(sorted(used_locs)) or recall_loc.display_name
                body = self.env._(
                    "Recalled stock moved to %(loc)s (%(pickings)s). Deviation %(dev)s "
                    "decides it: Release returns it to the locations it came from, "
                    "Reject sends it to Disposal.",
                    loc=loc_names, pickings=', '.join(created.mapped('name')),
                    dev=rec.deviation_id.name)
            else:
                body = self.env._(
                    "No stock was moved to %(loc)s. Deviation %(dev)s records the QA "
                    "decision on the batches.",
                    loc=recall_loc.display_name, dev=rec.deviation_id.name)
            rec.message_post(body=body)
        return True

    def _pharma_open_deviation(self):
        """Quality deviation (stage Recall) on the stock in the recall location;
        an open one of the recall is reused."""
        self.ensure_one()
        if self.deviation_id and self.deviation_id.status != 'closed':
            return self.deviation_id
        first_lot = self.batch_ids[:1].lot_id
        self.deviation_id = self.env['pharma.deviation'].sudo().create({
            'stage': 'recall',
            'classification': DEVIATION_CLASS.get(self.recall_class, 'major'),
            'lot_id': first_lot.id,
            'description': self.env._(
                "PRODUCT RECALL %(name)s: %(reason)s. Recalled stock held in %(loc)s; "
                "Release returns it to the locations it came from, Reject sends it "
                "to Disposal.",
                name=self.name, reason=self.reason or '',
                loc=self.location_dest_id.display_name),
        })
        return self.deviation_id

    # ------------------------------------------------------------------
    # QA Decision -> Closed
    # ------------------------------------------------------------------
    def _pharma_apply_qa_decision(self):
        """The deviation is closed: Release puts the recalled stock back where it
        came from (batch Released again), Reject sends it to Disposal
        (batch Rejected)."""
        for rec in self.filtered(lambda r: r.state == 'qa_decision'):
            deviation = rec.deviation_id
            company = rec.company_id or self.env.company
            warehouse = company_warehouse(self.env, company)
            int_type = picking_type(self.env, warehouse, 'internal')
            origin = self.env._("%(recall)s / %(deviation)s",
                                recall=rec.name, deviation=deviation.name)
            created = self.env['stock.picking']
            lots = rec.batch_ids.lot_id
            if deviation.disposition == 'release':
                rec._pharma_restore_batch_lot_statuses()
                created |= rec._pharma_return_held_stock(int_type, origin, warehouse)
                where = self.env._("back to the locations it came from")
            else:
                disposal = warehouse.sudo()._get_or_create_dispose_location()
                for lot in lots:
                    lot.sudo().action_reject_lot()
                    pickings, _left = move_internal_lot_stock(
                        self.env, lot, disposal, int_type, origin)
                    created |= pickings
                where = disposal.display_name
            rec.internal_recovery_picking_ids = [(4, p.id) for p in created]
            rec.write({
                'state': 'closed',
                'qa_closed_by': self.env.user.id,
                'qa_closed_on': fields.Datetime.now(),
            })
            rec.message_post(body=self.env._(
                "Deviation %(dev)s closed as %(decision)s: recalled stock moved %(where)s"
                "%(pickings)s. Recall closed by %(user)s.",
                dev=deviation.name,
                decision=dict(deviation._fields['disposition'].selection).get(
                    deviation.disposition, deviation.disposition),
                where=where,
                pickings=(' (%s)' % ', '.join(created.mapped('name'))) if created else '',
                user=self.env.user.name))

    def _pharma_return_held_stock(self, int_type, origin, warehouse):
        """Stock of the batches held in the recall location goes back where it
        came from: our own stock to the location it was taken from, stock
        recovered or returned from customers to the location it was delivered
        from (else the batch's storage location)."""
        self.ensure_one()
        pickings = self._pharma_stock_pickings()
        moved = self.env['stock.picking']
        for lot in self.batch_ids.lot_id:
            moved |= return_to_origin(
                self.env, lot, pickings, self._pharma_recall_location(lot), int_type,
                origin, release_location(self.env, lot, warehouse))
        return moved

    def action_close_recall(self):
        """Close a recall whose deviation is already closed."""
        self.ensure_one()
        self._check_pharma_group(QA_GROUP, self.env._(
            "Only QA can complete and close a product recall."))
        if self.state != 'qa_decision':
            raise UserError(self.env._(
                "Only a recall in QA Decision can be closed."))
        if self.deviation_status != 'closed':
            raise UserError(self.env._(
                "Close deviation %s with its QA decision (Release or Reject) first: "
                "the recall closes with it.", self.deviation_id.name or ''))
        self._pharma_apply_qa_decision()
        return True

    def action_open_destruction_wizard(self):
        """Open the Destruction wizard pre-populated with disposed lots of this recall."""
        self.ensure_one()
        self._check_pharma_group(QA_GROUP, self.env._(
            "Only QA can initiate controlled pharmaceutical destruction."
        ))
        if self.state != 'closed' or self.deviation_disposition != 'reject':
            raise UserError(self.env._(
                "Destruction applies only to closed recalls rejected by QA."
            ))
        if self.destroyed:
            raise UserError(self.env._(
                "Recall %s has already been destroyed.", self.name
            ))
        company = self.company_id or self.env.company
        warehouse = company_warehouse(self.env, company)
        disposal = warehouse.sudo()._get_or_create_dispose_location()
        Quant = self.env['stock.quant'].sudo()
        wizard_lines = []
        for lot in self.batch_ids.lot_id:
            disposal_quants = Quant.search([
                ('product_id', '=', lot.product_id.id),
                ('lot_id', '=', lot.id),
                ('location_id', '=', disposal.id),
                ('quantity', '>', 0),
            ])
            on_hand = sum(max(0.0, q.quantity - q.reserved_quantity) for q in disposal_quants)
            if on_hand > 0:
                wizard_lines.append((0, 0, {
                    'product_id': lot.product_id.id,
                    'lot_id': lot.id,
                    'location_id': disposal.id,
                    'available_qty': on_hand,
                    'quantity': on_hand,
                }))
        if not wizard_lines:
            raise UserError(self.env._(
                "No disposed stock of recall %(recall)s remains available in %(location)s.",
                recall=self.name, location=disposal.display_name,
            ))
        wizard = self.env['pharma.destruction.wizard'].create({
            'recall_id': self.id,
            'company_id': company.id,
            'line_ids': wizard_lines,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Controlled Destruction'),
            'res_model': 'pharma.destruction.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.ondelete(at_uninstall=False)
    def _unlink_restore_held_lots(self):
        """A deleted recall releases the investigation hold it put on its batches."""
        for rec in self.filtered(lambda r: r.state in ('draft', 'under_evaluation')):
            rec._pharma_restore_batch_lot_statuses()

    def _pharma_lots_held_elsewhere(self, lots):
        """Lots of ``lots`` another open recall still holds: recalled by it
        (Initiated onwards) or put On Hold by its investigation."""
        lines = self.env['pharma.recall.batch'].sudo().search([
            ('recall_id', 'not in', self.ids),
            ('recall_id.state', 'not in', DONE_STATES),
            ('lot_id', 'in', lots.ids),
        ])
        return lines.filtered(
            lambda b: b.recall_id.state in ACTIVE_STATES or b.previous_lot_status
        ).lot_id

    def _pharma_hold_batches(self, reason, lots=None):
        """Investigation of a possible defect: the saleable batches in scope
        (or ``lots`` of them) go On Hold so they are not delivered meanwhile;
        their status is kept to be restored if the recall is not needed."""
        for rec in self.filtered(lambda r: r.state in ('draft', 'under_evaluation')):
            held = self.env['stock.lot']
            for batch_line in rec.sudo().batch_ids:
                lot = batch_line.lot_id
                if not lot or (lots is not None and lot not in lots) \
                        or lot.lot_status not in HOLD_FROM_STATUSES:
                    continue
                if not batch_line.previous_lot_status:
                    batch_line.sudo().previous_lot_status = lot.lot_status
                lot.sudo().write({'lot_status': 'on_hold'})
                held |= lot
            if held:
                rec.sudo().message_post(body=self.env._(
                    "Batch %(lots)s put On Hold: %(reason)s. No delivery until the "
                    "recall decides.", lots=', '.join(held.mapped('name')), reason=reason))

    def _pharma_restore_batch_lot_statuses(self, batch_lines=None):
        """Restore each batch's status from before this recall (recalled, or
        held during the investigation) unless another open recall holds it."""
        self.ensure_one()
        # Lot statuses are read and written elevated: QA cancelling or
        # deciding a recall need not have Inventory rights.
        batch_lines = (self.batch_ids if batch_lines is None else batch_lines).sudo()
        other_lots = self._pharma_lots_held_elsewhere(batch_lines.lot_id)
        restored = self.env['stock.lot']
        for batch_line in batch_lines:
            lot = batch_line.lot_id
            if lot in other_lots:
                continue
            if lot.lot_status == 'recalled':
                target = batch_line.previous_lot_status or 'released'
            elif lot.lot_status == 'on_hold' and batch_line.previous_lot_status:
                target = batch_line.previous_lot_status
            else:
                continue
            if target != lot.lot_status:
                lot.sudo().write({'lot_status': target})
                restored |= lot
        if restored:
            self.sudo().message_post(body=self.env._(
                "Batch %s back to its status from before the recall.",
                ', '.join(restored.mapped('name'))))
        return restored

    def action_cancel(self):
        """Recall created by mistake: cancelled, its batches restored to prior status."""
        self._check_pharma_group(QA_GROUP, self.env._(
            "Only QA can cancel a product recall."))
        for rec in self:
            if rec.state not in ('draft', 'under_evaluation', 'initiated'):
                raise UserError(self.env._(
                    "A recall can be cancelled only before the Recovery stage."))
            rec.state = 'cancelled'
            rec._pharma_restore_batch_lot_statuses()
            rec.message_post(body=self.env._("Recall cancelled by %s.", self.env.user.name))
        return True

    def _pharma_retention_issues(self):
        """Return a list of blocking retention-sample or CoA-check messages."""
        self.ensure_one()
        if self.retention_verdict == 'genuine':
            return []
        if self.retention_verdict == 'not_genuine':
            return [self.env._("The CoA check of the reserve sample passed: the defect is "
                               "Not Genuine, nothing is moved.")]
        missing_batches = self.batch_ids.filtered(lambda b: b.lot_id and not b.withdrawal_id)
        if missing_batches:
            issues = reserve_sample_issues(self.env, missing_batches.lot_id)
            issues.append(self.env._(
                "Click Start Evaluation: it withdraws the reserve sample and loads its "
                "CoA parameters."))
            issues.append(self.env._(
                "Click Initiate Recall: the CoA check decides whether the batch is recalled."))
            return issues
        return retention_check_issues(
            self.env, self.batch_ids.lot_id, self.withdrawal_id,
            self.retention_check_line_ids, self.retention_verdict, self.env._('the recall'),
            self.env._("Click Initiate Recall: the CoA check decides whether the batch is "
                       "recalled."),
            withdraw_step=self.env._(
                "Click Start Evaluation: it withdraws the reserve sample and loads its "
                "CoA parameters."))

    def _pharma_load_coa_lines(self):
        """CoA parameters of each sampled batch to re-test on its reserve sample."""
        loaded = []
        for batch_line in self.batch_ids.filtered(lambda b: b.lot_id and b.withdrawal_id):
            lot = batch_line.withdrawal_id.sample_id.lot_id or batch_line.lot_id
            if self.retention_check_line_ids.filtered(lambda line: line.lot_id == lot and line.coa_line_id):
                continue
            vals = coa_check_line_vals(self.env, lot)
            if vals:
                for v in vals:
                    v['lot_id'] = lot.id
                self.sudo().retention_check_line_ids = [(0, 0, v) for v in vals]
                loaded.extend(vals)
            else:
                self.message_post(body=self.env._(
                    "Batch %s has no CoA results: add the parameters tested on the reserve "
                    "sample in the CoA Check.", lot.name))
        return loaded

    def action_load_coa_lines(self):
        """Load CoA parameters from the batch CoA into retention_check_line_ids."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can run the CoA check."))
        if not self.batch_ids.filtered('withdrawal_id') and not self.withdrawal_id:
            raise UserError(self.env._("Withdraw the reserve sample first."))
        if self.retention_verdict:
            raise UserError(self.env._("The CoA parameters are already loaded."))
        if not self._pharma_load_coa_lines():
            if self.retention_check_line_ids.filtered('coa_line_id'):
                raise UserError(self.env._("The CoA parameters are already loaded."))
            lot_names = ', '.join(
                (self.batch_ids.lot_id or self.withdrawal_id.sample_id.lot_id).mapped('name')
            )
            raise UserError(self.env._(
                "Batch %s has no CoA results: add the parameters tested on the reserve "
                "sample.", lot_names))

    def _pharma_record_coa_verdict(self):
        """Recall of a manufacturing defect: QA's CoA check of each batch's
        reserve sample decides the verdict per lot and overall when Recall is
        clicked (any failed parameter is a genuine defect)."""
        self.ensure_one()
        if self.cause != 'manufacturing_defect' or self.retention_verdict:
            return
        missing = self._pharma_retention_issues()[:-1]
        if missing:
            raise UserError(self.env._(
                "Recall %(name)s is for a manufacturing defect: the reserve sample must "
                "be checked against the CoA first.\n- %(steps)s",
                name=self.name, steps='\n- '.join(missing)))
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA can initiate the recall of a manufacturing defect: the "
                       "CoA check of the reserve sample decides it."))
        multi = len(self.batch_ids) > 1
        all_failed = self.env['pharma.retention.check.line']
        for batch_line in self.batch_ids:
            lot_lines = self.retention_check_line_ids.filtered(
                lambda line: line.lot_id == batch_line.lot_id or (not line.lot_id and not multi)
            )
            batch_verdict, failed = coa_check_verdict(self.env, lot_lines)
            batch_line.sudo().retention_verdict = batch_verdict
            all_failed |= failed
        verdict = 'genuine' if any(
            b.retention_verdict == 'genuine' for b in self.batch_ids
        ) else 'not_genuine'
        token = _verdict_write.set(True)
        try:
            self.retention_verdict = verdict
        finally:
            _verdict_write.reset(token)
        self.message_post(body=self.env._(
            "CoA check of the reserve sample: %(verdict)s (%(failed)s parameter(s) out of "
            "specification). %(summary)s",
            verdict=dict(RETENTION_VERDICTS)[verdict], failed=len(all_failed),
            summary=coa_check_summary(self.env, self.retention_check_line_ids)))

    def action_view_complaints(self):
        """Open the list/form view of complaints linked to this recall."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Complaints'),
            'res_model': 'pharma.complaint',
            'view_mode': 'list,form',
            'domain': [('recall_id', '=', self.id)],
        }

    def action_view_recovery_pickings(self):
        """Open incoming and internal transfers created for recalled stock."""
        self.ensure_one()
        pickings = self._pharma_stock_pickings()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Recalled Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
        }
        if len(pickings) == 1:
            action.update({'view_mode': 'form', 'res_id': pickings.id})
        return action

    def _pharma_withdraw_reserve_sample(self):
        """Withdraw one retention reserve sample (purpose Recall) per batch in
        scope and load the CoA parameters of each batch."""
        self.ensure_one()
        pending_batches = self.batch_ids.filtered(lambda b: b.lot_id and not b.withdrawal_id)
        if not pending_batches:
            return self.withdrawal_id
        issues = reserve_sample_issues(self.env, pending_batches.mapped('lot_id'))
        if issues:
            raise UserError('\n'.join(issues))
        withdrawals = self.env['pharma.retention.withdrawal']
        Sample = self.env['pharma.retention.sample']
        Withdrawal = self.env['pharma.retention.withdrawal'].sudo()
        for batch_line in pending_batches:
            sample = Sample.search([
                ('lot_id', '=', batch_line.lot_id.id),
                ('state', '=', 'retained'),
                ('remaining_qty', '>', 0),
            ], limit=1)
            withdrawal = Withdrawal.create({
                'sample_id': sample.id,
                'purpose': 'recall',
                'quantity': 1.0,
                'date': fields.Date.today(),
                'reason': self.env._(
                    "Withdrawn for Product Recall %(recall)s investigation (Batch %(lot)s).",
                    recall=self.name, lot=batch_line.lot_id.name,
                ),
                'reference': self.name,
                'owner_id': self.env.user.id,
            })
            batch_line.sudo().withdrawal_id = withdrawal
            withdrawals |= withdrawal
            self.message_post(body=self.env._(
                'Retention sample withdrawn from %s for recall retesting.', sample.name
            ))
        if not self.withdrawal_id and self.batch_ids[:1].withdrawal_id:
            self.withdrawal_id = self.batch_ids[:1].withdrawal_id
        self._pharma_load_coa_lines()
        return withdrawals[:1]

    def action_view_stock_moves(self):
        """Open the move lines (Moves History) of every recall transfer."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('stock.stock_move_line_action')
        action.update({
            'name': self.env._('Stock Moves: %s', self.name),
            'domain': [('picking_id', 'in', self._pharma_stock_pickings().ids)],
            'context': {'create': 0},
        })
        return action

    def action_view_deviation(self):
        """Open the linked quality deviation."""
        self.ensure_one()
        if not self.deviation_id:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Quality Deviation'),
            'res_model': 'pharma.deviation',
            'res_id': self.deviation_id.id,
            'view_mode': 'form',
        }

    def action_view_withdrawal(self):
        """Open the linked retention withdrawal record(s)."""
        self.ensure_one()
        withdrawals = self.batch_ids.withdrawal_id | self.withdrawal_id
        if not withdrawals:
            return False
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Sample Withdrawals'),
            'res_model': 'pharma.retention.withdrawal',
            'view_mode': 'list,form',
            'domain': [('id', 'in', withdrawals.ids)],
        }
        if len(withdrawals) == 1:
            action.update({
                'name': self.env._('Sample Withdrawal'),
                'view_mode': 'form',
                'res_id': withdrawals.id,
            })
        return action

