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
from odoo import api, fields, models
from odoo.exceptions import UserError

# Taken from the batch CoA, never edited on the check.
COA_FIELDS = {'coa_line_id', 'lot_id', 'parameter', 'expected_min', 'expected_max', 'coa_value', 'uom'}
OWNER_FIELDS = {'recall_id'}


class PharmaRetentionCheckLine(models.Model):
    """One CoA parameter re-tested on the withdrawn reserve sample."""
    _name = 'pharma.retention.check.line'
    _description = 'Retention Sample CoA Check'
    _order = 'id'

    recall_id = fields.Many2one(
        comodel_name='pharma.recall', index=True, ondelete='cascade',
        help='Recall whose manufacturing defect is checked.')
    lot_id = fields.Many2one(
        comodel_name='stock.lot', string='Batch / Lot', index=True, ondelete='restrict',
        help='Batch or lot this CoA parameter belongs to.')
    coa_line_id = fields.Many2one(
        comodel_name='pharma.coa.line', string='CoA Result', readonly=True, ondelete='set null',
        help='Result on the Certificate of Analysis of the batch this parameter comes from.')
    parameter = fields.Char(required=True, help='Tested parameter.')
    expected_min = fields.Float(string='Min', help='Lower specification limit.')
    expected_max = fields.Float(string='Max', help='Upper specification limit.')
    uom = fields.Char(string='UoM', help='Unit of the values.')
    coa_value = fields.Float(
        string='CoA Value', readonly=True,
        help='Value certified on the CoA when the batch was released.')
    retest_value = fields.Float(
        string='Re-test Value', help='Value measured on the withdrawn reserve sample.')
    measured = fields.Boolean(
help='A re-test value was entered.')
    status = fields.Selection(
        selection=[('pending', 'Pending'), ('pass', 'Pass'), ('fail', 'Fail')],
        string='Result', compute='_compute_status', store=True, readonly=False,
        help='Pass when the re-test value is within the CoA limits. Without numeric '
             'limits QA sets Pass or Fail.')

    @api.depends('measured', 'retest_value', 'expected_min', 'expected_max')
    def _compute_status(self):
        """Compute pass/fail/pending status from measured retest value and limits."""
        for line in self:
            if not line.measured:
                line.status = 'pending'
            elif line.expected_min or line.expected_max:
                line.status = 'pass' if line.expected_min <= line.retest_value <= line.expected_max \
                    else 'fail'
            elif line.status == 'pending':
                line.status = 'pending'

    @api.onchange('retest_value')
    def _onchange_retest_value(self):
        """Mark the line as measured when a retest value is entered."""
        self.measured = True

    def _pharma_owner(self):
        """Return the owning recall record for this CoA check line."""
        self.ensure_one()
        return self.recall_id

    def _pharma_check_editable(self):
        """Raise UserError if the owning recall's CoA check is already confirmed."""
        for line in self:
            owner = line._pharma_owner()
            if owner.retention_verdict:
                raise UserError(self.env._(
                    "The CoA check of %s is confirmed and cannot change.", owner.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        """Create CoA check lines, inferring lot_id and enforcing editability."""
        for vals in vals_list:
            if 'retest_value' in vals or vals.get('status') in ('pass', 'fail'):
                vals['measured'] = True
            if vals.get('coa_line_id') and not self.env.su:
                raise UserError(self.env._("CoA parameters are loaded with Load CoA Parameters."))
            if not vals.get('lot_id'):
                if vals.get('coa_line_id'):
                    coa_lot = self.env['pharma.coa.line'].sudo().browse(vals['coa_line_id']).coa_id.lot_id
                    if coa_lot:
                        vals['lot_id'] = coa_lot.id
                elif vals.get('recall_id'):
                    batches = self.env['pharma.recall'].browse(vals['recall_id']).batch_ids
                    if len(batches) == 1 and batches.lot_id:
                        vals['lot_id'] = batches.lot_id.id
        lines = super().create(vals_list)
        lines._pharma_check_editable()
        return lines

    def write(self, vals):
        """Update CoA check lines while protecting CoA-sourced fields and confirmed checks."""
        self._pharma_check_editable()
        if OWNER_FIELDS & set(vals):
            raise UserError(self.env._("A CoA check line cannot move to another record."))
        if COA_FIELDS & set(vals) and self.filtered('coa_line_id') and not self.env.su:
            raise UserError(self.env._(
                "The parameter and limits come from the batch CoA and cannot be changed."))
        if 'retest_value' in vals or vals.get('status') in ('pass', 'fail'):
            vals = dict(vals, measured=True)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_confirmed(self):
        """Prevent deleting CoA-sourced lines or lines on confirmed checks."""
        self._pharma_check_editable()
        if self.filtered('coa_line_id') and not self.env.su:
            raise UserError(self.env._("A CoA parameter cannot be removed from the check."))
