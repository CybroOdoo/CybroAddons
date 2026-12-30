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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models


class PharmaDeviation(models.Model):
    """Extends deviation lifecycle for cold chain storage and transport excursions."""
    _inherit = 'pharma.deviation'

    stage = fields.Selection(
        selection_add=[
            ('storage', 'Storage'),
            ('transport', 'Transport'),
        ],
        ondelete={'storage': 'cascade', 'transport': 'cascade'},
    )
    cold_excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        string='Cold Chain Excursion',
        readonly=True,
        help='Temperature excursion record that triggered this quality deviation.',
    )

    def _pharma_dispose_rejected_lot(self):
        """Overrides lot segregation for cold chain deviations.

        Standard pharma deviations reject and move the whole lot. For cold chain excursions,
        only the stock units physically exposed to the excursion are rejected, unless QA has
        explicitly extended the hold to the whole batch.
        """
        res = None
        for rec in self:
            if rec.cold_excursion_id:
                # Only reject the held quantities in the excursion
                rec.cold_excursion_id.action_qa_reject()
                rec.message_post(body=self.env._(
                    "Cold chain partial disposition: Only affected units in excursion %(exc)s were moved to Rejected location. "
                    "Remainder of the batch remains untouched.",
                    exc=rec.cold_excursion_id.name
                ))
            else:
                res = super(PharmaDeviation, rec)._pharma_dispose_rejected_lot()
        return res

    def action_close(self):
        """Synchronizes deviation closing disposition with linked excursion."""
        for rec in self:
            if rec.cold_excursion_id and rec.cold_excursion_id.state in ('open', 'under_investigation'):
                if not rec.cold_excursion_id.stability_note:
                    rec.cold_excursion_id.stability_note = rec.root_cause or rec.description
                if rec.disposition == 'release':
                    rec.cold_excursion_id.action_qa_release()
                elif rec.disposition == 'reject':
                    rec.cold_excursion_id.action_qa_reject()
        return super().action_close()

