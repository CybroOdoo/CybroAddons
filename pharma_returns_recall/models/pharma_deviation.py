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
from odoo import fields, models


class PharmaDeviation(models.Model):
    """Extends pharma.deviation with Customer Complaint and Recall stages."""
    _inherit = 'pharma.deviation'

    stage = fields.Selection(
        selection_add=[
            ('customer_complaint', 'Customer Complaint'),
            ('recall', 'Recall'),
            ('sales_return', 'Sales Return'),
        ],
        ondelete={
            'customer_complaint': 'cascade',
            'recall': 'cascade',
            'sales_return': 'cascade',
        },
        help='Investigation and resolution lifecycle stage of the deviation.',
    )

    def _pharma_recalls(self):
        """Return all recalls linked to these deviations."""
        return self.env['pharma.recall'].sudo().search([('deviation_id', 'in', self.ids)])

    def _pharma_return_pickings(self):
        """Return all sales-return pickings linked to these deviations."""
        return self.env['stock.picking'].sudo().search([
            ('pharma_deviation_id', 'in', self.ids), ('return_id', '!=', False)])

    def _pharma_dispose_rejected_lot(self):
        """A recall deviation: the recall sends its own stock to Disposal. A
        sales return deviation: only the returned stock goes to Disposal (the
        batch itself is not rejected)."""
        if self.stage == 'recall' and self._pharma_recalls():
            return False
        if self.stage == 'sales_return' and self._pharma_return_pickings():
            return False
        return super()._pharma_dispose_rejected_lot()

    def action_close(self):
        """Apply QA return disposition (restock or disposal) when closing a sales
        return deviation; a recall deviation releases or disposes the recalled
        stock and closes its recall."""
        res = super().action_close()
        # Elevated after the QA check of super(): sudo keeps the closing user.
        self.filtered(lambda d: d.stage == 'recall')._pharma_recalls()._pharma_apply_qa_decision()
        for rec in self:
            if rec.stage != 'sales_return':
                continue
            return_pickings = self.env['stock.picking'].search([
                ('pharma_deviation_id', '=', rec.id),
                ('return_id', '!=', False),
                ('state', '=', 'done'),
                ('pharma_qa_decision', '=', 'pending'),
            ])
            for picking in return_pickings:
                if rec.disposition == 'release':
                    picking.action_pharma_qa_restock()
                elif rec.disposition == 'reject':
                    picking._pharma_dispose_returned_stock()
        return res

