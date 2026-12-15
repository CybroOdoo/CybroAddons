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
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    qc_pass_rate = fields.Float(
        compute='_compute_quality_performance', string='Quality Pass Rate (%)',
        help='The percentage of quality checks that passed for products received from this vendor.'
    )
    qc_return_rate = fields.Float(
        compute='_compute_quality_performance', string='Return Rate (%)',
        help='The percentage of stock receipts that resulted in returns for this vendor.'
    )
    vendor_quality_score = fields.Float(
        compute='_compute_quality_performance', string='Quality Score (%)',
        help='Overall vendor quality rating score (weighted 80% on pass rate and 20% on return rate).'
    )
    total_inspections = fields.Integer(
        compute='_compute_quality_performance',
        help='Total number of completed quality checks associated with receipts from this vendor.'
    )
    failed_inspections = fields.Integer(
        compute='_compute_quality_performance',
        help='Number of failed quality checks associated with receipts from this vendor.'
    )

    def _compute_quality_performance(self):
        """
        Computes the quality metrics and score for this partner/vendor,
        including pass rate, return rate, total and failed inspections, and overall quality score.
        """
        for partner in self:
            # 1. Total Inspections & Failed Inspections
            checks = self.env['quality.check'].search([
                ('picking_id.partner_id', '=', partner.id),
                ('state', '=', 'completed')
            ])
            total_checks = len(checks)
            failed_checks = len(checks.filtered(lambda c: c.result == 'fail'))
            pass_checks = total_checks - failed_checks

            pass_rate = (pass_checks / total_checks * 100.0) if total_checks > 0 else 100.0

            # 2. Receipts & Returns
            receipts = self.env['stock.picking'].search([
                ('partner_id', '=', partner.id),
                ('picking_type_id.code', '=', 'incoming'),
                ('state', '=', 'done')
            ])
            total_receipts = len(receipts)

            returns = self.env['stock.picking'].search([
                ('partner_id', '=', partner.id),
                ('state', '=', 'done'),
                '|',
                ('move_ids.origin_returned_move_id.picking_id', 'in', receipts.ids),
                ('origin', 'like', 'Return of failed quality checks from %')
            ])
            total_returns = len(returns)

            return_rate = (total_returns / total_receipts * 100.0) if total_receipts > 0 else 0.0
            if return_rate > 100.0:
                return_rate = 100.0

            # 3. Quality Score Formula
            if total_checks > 0 or total_receipts > 0:
                score = pass_rate * 0.8 + (100.0 - return_rate) * 0.2
            else:
                score = 100.0

            partner.total_inspections = total_checks
            partner.failed_inspections = failed_checks
            partner.qc_pass_rate = round(pass_rate, 2)
            partner.qc_return_rate = round(return_rate, 2)
            partner.vendor_quality_score = round(score, 2)
