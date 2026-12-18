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
from __future__ import annotations

from odoo import api, fields, models, Command, _
from odoo.exceptions import AccessError, UserError

HOSPITAL_BILLING_TYPES = [
    ('opd', 'OPD'),
    ('ipd', 'IPD'),
    ('pharmacy', 'Pharmacy'),
    ('lab', 'Laboratory'),
    ('other', 'Other'),
]

# Status buckets shown by the billing board, the dashboards and the billing
# report, expressed on the native invoice ``state``/``payment_state``.
HOSPITAL_STATUS_DOMAINS = {
    'draft': [('state', '=', 'draft')],
    'unpaid': [('state', '=', 'posted'), ('payment_state', 'in', ['not_paid', 'partial'])],
    'paid': [('state', '=', 'posted'), ('payment_state', 'in', ['paid', 'in_payment'])],
    'cancelled': [('state', '=', 'cancel')],
}

# Source-document links carried over to the insurer-share invoice.
HOSPITAL_SOURCE_FIELDS = (
    'hospital_patient_id',
    'hospital_billing_type',
    'hospital_appointment_id',
    'hospital_opd_id',
    'hospital_ipd_id',
    'hospital_prescription_id',
    'hospital_lab_request_id',
    'hospital_insurance_company_id',
    'hospital_insurance_policy_no',
    'hospital_insurance_coverage_pct',
)


class AccountMove(models.Model):
    """Customer invoices issued for hospital services.

    A hospital invoice (``hospital_billing_type`` set) is created as a draft
    from an appointment, OPD visit, IPD admission, prescription or lab
    request. When it carries an insurer with a coverage percentage, posting
    it splits every line between the patient and a second invoice addressed
    to the insurer, and both invoices are posted together.
    """

    _inherit = 'account.move'

    hospital_patient_id = fields.Many2one(
        comodel_name='hospital.patient',
        string='Patient',
        index=True,
    )
    hospital_billing_type = fields.Selection(
        selection=HOSPITAL_BILLING_TYPES,
        string='Hospital Billing Type',
        index=True,
    )
    hospital_appointment_id = fields.Many2one(
        comodel_name='hospital.appointment',
        string='Appointment',
        index=True,
        copy=False,
    )
    hospital_opd_id = fields.Many2one(
        comodel_name='hospital.opd',
        string='OPD Consultation',
        index=True,
        copy=False,
    )
    hospital_ipd_id = fields.Many2one(
        comodel_name='hospital.ipd',
        string='IPD Admission',
        index=True,
        copy=False,
    )
    hospital_prescription_id = fields.Many2one(
        comodel_name='hospital.prescription',
        string='Prescription',
        index=True,
        copy=False,
    )
    hospital_lab_request_id = fields.Many2one(
        comodel_name='hospital.lab.request',
        string='Lab Request',
        index=True,
        copy=False,
    )
    hospital_insurance_company_id = fields.Many2one(
        comodel_name='hospital.insurance.company',
        string='Insurance Company',
        index=True,
    )
    hospital_insurance_policy_no = fields.Char(string='Policy Number')
    hospital_insurance_coverage_pct = fields.Float(
        string='Insurance Coverage %',
        digits=(5, 2),
    )
    hospital_invoice_role = fields.Selection(
        selection=[
            ('patient', 'Patient Share'),
            ('insurer', 'Insurer Share'),
        ],
        string='Invoice Share',
        compute='_compute_hospital_invoice_role',
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
    )
    hospital_split_move_id = fields.Many2one(
        comodel_name='account.move',
        string='Split Invoice',
        help="Patient-share invoice <-> insurer-share invoice generated from "
             "the same hospital invoice when it was posted.",
        readonly=True,
        index=True,
        copy=False,
    )
    hospital_insurance_amount = fields.Monetary(
        string='Insurance Amount',
        compute='_compute_hospital_insurance_amount',
        store=True,
        copy=False,
    )

    _hospital_insurance_coverage_pct_range = models.Constraint(
        'CHECK(hospital_insurance_coverage_pct >= 0 AND hospital_insurance_coverage_pct <= 100)',
        "The insurance coverage must be between 0% and 100%.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Restrict creation of hospital invoices to billing officers and managers."""
        if not self.env.su:
            is_billing_or_manager = (
                self.env.user.has_group('medico_hospital_management.group_hospital_billing') or
                self.env.user.has_group('medico_hospital_management.group_hospital_manager')
            )
            for vals in vals_list:
                if vals.get('hospital_billing_type') or vals.get('hospital_patient_id'):
                    if not is_billing_or_manager:
                        raise AccessError(_("Only hospital billing officers and managers can create hospital invoices."))
        return super().create(vals_list)

    def write(self, vals):
        """Restrict modifying hospital billing fields or insurance to billing officers and managers."""
        if not self.env.su:
            hospital_billing_keys = {'hospital_billing_type', 'hospital_patient_id', 'hospital_insurance_company_id'}
            if hospital_billing_keys.intersection(vals):
                is_billing_or_manager = (
                    self.env.user.has_group('medico_hospital_management.group_hospital_billing') or
                    self.env.user.has_group('medico_hospital_management.group_hospital_manager')
                )
                if not is_billing_or_manager:
                    raise AccessError(_("Only hospital billing officers and managers can modify hospital billing details."))
        return super().write(vals)

    @api.depends('hospital_billing_type', 'move_type')
    def _compute_hospital_invoice_role(self):
        """Hospital customer invoices are the patient's share unless the
        split on posting created them as the insurer's share."""
        for move in self:
            if not move.hospital_billing_type or move.move_type != 'out_invoice':
                move.hospital_invoice_role = False
            elif not move.hospital_invoice_role:
                move.hospital_invoice_role = 'patient'

    @api.depends('hospital_invoice_role', 'amount_total', 'hospital_split_move_id.amount_total')
    def _compute_hospital_insurance_amount(self):
        """Amount billed to the insurer for this visit: the insurer invoice's
        total, seen from either side of the split."""
        for move in self:
            if move.hospital_invoice_role == 'insurer':
                move.hospital_insurance_amount = move.amount_total
            else:
                move.hospital_insurance_amount = move.hospital_split_move_id.amount_total

    @api.onchange('hospital_insurance_company_id')
    def _onchange_hospital_insurance_company_id(self):
        """Pre-fill the coverage with the insurer's default percentage."""
        if self.hospital_insurance_company_id:
            self.hospital_insurance_coverage_pct = self.hospital_insurance_company_id.coverage_percentage

    @api.onchange('hospital_patient_id')
    def _onchange_hospital_patient_id(self):
        """Bill the patient's contact on a patient-share invoice."""
        if self.hospital_patient_id and self.hospital_invoice_role != 'insurer':
            self.partner_id = self.hospital_patient_id.partner_id

    def _hospital_is_hospital(self) -> bool:
        """Whether this move was issued for hospital services."""
        self.ensure_one()
        return bool(self.hospital_billing_type)

    # ------------------------------------------------------------------
    # Insurance split
    # ------------------------------------------------------------------

    def _hospital_needs_split(self) -> bool:
        """Whether posting this invoice must bill part of it to an insurer."""
        self.ensure_one()
        return bool(
            self.move_type == 'out_invoice'
            and self.hospital_invoice_role == 'patient'
            and self.hospital_insurance_company_id
            and self.hospital_insurance_coverage_pct > 0
            and not self.hospital_split_move_id
        )

    def _hospital_split_insurance_share(self):
        """Move the covered share of each line onto a new insurer invoice.

        Every product line keeps ``100 - coverage`` % of its unit price on
        the patient invoice; an identical line priced at the covered share
        goes to a draft invoice addressed to the insurer's contact. Both
        invoices are linked to each other through ``hospital_split_move_id``.

        :return: the insurer invoices created, still in draft
        """
        insurer_moves = self.browse()
        for move in self:
            insurer = move.hospital_insurance_company_id
            insurer._hospital_ensure_partner()
            pct = move.hospital_insurance_coverage_pct
            patient_updates, insurer_lines = [], []
            for line in move.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
                insurer_price = move.currency_id.round(line.price_unit * pct / 100)
                patient_updates.append(Command.update(line.id, {
                    'price_unit': line.price_unit - insurer_price,
                }))
                insurer_lines.append(Command.create({
                    'product_id': line.product_id.id,
                    'name': self.env._(
                        "%(label)s (insurance %(coverage)s%%)",
                        label=line.name or '', coverage=f'{pct:g}',
                    ),
                    'quantity': line.quantity,
                    'product_uom_id': line.product_uom_id.id,
                    'price_unit': insurer_price,
                    'discount': line.discount,
                    'tax_ids': [Command.set(line.tax_ids.ids)],
                    'account_id': line.account_id.id,
                    'analytic_distribution': line.analytic_distribution,
                }))
            insurer_move = self.create({
                'move_type': 'out_invoice',
                'partner_id': insurer.partner_id.id,
                'company_id': move.company_id.id,
                'currency_id': move.currency_id.id,
                'journal_id': move.journal_id.id,
                'invoice_date': move.invoice_date,
                **{fname: move._fields[fname].convert_to_write(move[fname], move)
                   for fname in HOSPITAL_SOURCE_FIELDS},
                'hospital_invoice_role': 'insurer',
                'hospital_split_move_id': move.id,
                'invoice_line_ids': insurer_lines,
            })
            move.write({
                'hospital_split_move_id': insurer_move.id,
                'invoice_line_ids': patient_updates,
            })
            insurer_moves |= insurer_move
        return insurer_moves

    def _post(self, soft=True):
        """Split insured hospital invoices before posting them.

        Done in ``_post`` (not ``action_post``) so invoices posted by any
        flow - including auto-posting - are split; the insurer invoices are
        posted in the same call as their patient invoice.
        """
        draft_moves = self.filtered(lambda move: move.state == 'draft')
        if not draft_moves and self and all(move.state == 'posted' for move in self):
            return self
        to_split = draft_moves.filtered(lambda move: move._hospital_needs_split())
        insurer_moves = to_split._hospital_split_insurance_share()
        posted = super(AccountMove, draft_moves | insurer_moves)._post(soft=soft)
        for move in to_split.filtered(lambda m: m.state == 'posted'):
            move.hospital_split_move_id.ref = move.name
        return posted

    def action_post(self):
        """Confirm/post customer invoices safely.

        If another billing officer confirmed the invoice concurrently or
        the invoice is already posted, serialize the operation with a row lock
        and return cleanly without throwing a server error.
        """
        if not self:
            return False
        # Acquire row lock to cleanly serialize concurrent confirmations
        self.flush_model()
        self.env.cr.execute(
            "SELECT id, state FROM account_move WHERE id IN %s FOR UPDATE",
            [tuple(self.ids)],
        )
        self.invalidate_recordset(['state'])
        draft_moves = self.filtered(lambda m: m.state == 'draft')
        if not draft_moves:
            # If all selected moves are already posted, return False gracefully
            if all(m.state == 'posted' for m in self):
                return False
            # Otherwise (e.g. cancelled), delegate to super to raise standard validation message
            return super().action_post()
        return super(AccountMove, draft_moves).action_post()

    def button_draft(self):
        """Block resetting a split invoice to draft.

        Its lines were re-priced against the insurer invoice when it was
        posted, so editing it alone would desynchronise the two shares.
        """
        if not self.env.context.get('hospital_cancel_split'):
            split = self.filtered('hospital_split_move_id')[:1]
            if split:
                raise UserError(_(
                    "Invoice %(invoice)s was split with invoice %(other)s for "
                    "the insurance share, so it cannot be reset to draft. "
                    "Cancel both invoices or reverse them with credit notes "
                    "instead.",
                    invoice=split.name, other=split.hospital_split_move_id.name,
                ))
        return super().button_draft()

    def button_cancel(self):
        """Cancel a split invoice together with its counterpart.

        The patient and insurer shares bill a single visit, so they are
        always cancelled as a pair.
        """
        moves = self | self.hospital_split_move_id.filtered(lambda m: m.state != 'cancel')
        return super(AccountMove, moves.with_context(hospital_cancel_split=True)).button_cancel()

    # ------------------------------------------------------------------
    # Board / dashboard helpers
    # ------------------------------------------------------------------

    @api.model
    def _hospital_status_bucket(self, state: str, payment_state: str) -> str | bool:
        """Map a native invoice status onto the hospital status buckets."""
        if state == 'draft':
            return 'draft'
        if state == 'cancel':
            return 'cancelled'
        if payment_state in ('not_paid', 'partial'):
            return 'unpaid'
        if payment_state in ('paid', 'in_payment'):
            return 'paid'
        return False

    @api.model
    def hospital_board_stats(self, domain=None) -> dict:
        """Aggregate hospital customer invoices for the boards and dashboards.

        :param list domain: optional extra domain (billing type, dates, ...)
            AND-ed with "hospital customer invoice"
        :return: ``{'currency_id': int, 'buckets': {draft|unpaid|paid|cancelled:
            {'count', 'amount_total', 'amount_residual'}}, 'billed',
            'collected', 'outstanding', 'domains': {bucket: domain}}``;
            amounts are in company currency and ``billed``/``collected``/
            ``outstanding`` only cover posted, non-reversed invoices.
        """
        base_domain = [
            ('move_type', '=', 'out_invoice'),
            ('hospital_billing_type', '!=', False),
            *(domain or []),
        ]
        buckets = {
            bucket: {'count': 0, 'amount_total': 0.0, 'amount_residual': 0.0}
            for bucket in HOSPITAL_STATUS_DOMAINS
        }
        billed = outstanding = 0.0
        groups = self._read_group(
            base_domain,
            ['state', 'payment_state'],
            ['__count', 'amount_total_signed:sum', 'amount_residual_signed:sum'],
        )
        for state, payment_state, count, total, residual in groups:
            if state == 'posted' and payment_state != 'reversed':
                billed += total
                outstanding += residual
            bucket = self._hospital_status_bucket(state, payment_state)
            if bucket:
                buckets[bucket]['count'] += count
                buckets[bucket]['amount_total'] += total
                buckets[bucket]['amount_residual'] += residual
        return {
            'currency_id': self.env.company.currency_id.id,
            'buckets': buckets,
            'billed': billed,
            'collected': billed - outstanding,
            'outstanding': outstanding,
            'domains': {
                bucket: base_domain + bucket_domain
                for bucket, bucket_domain in HOSPITAL_STATUS_DOMAINS.items()
            },
        }
