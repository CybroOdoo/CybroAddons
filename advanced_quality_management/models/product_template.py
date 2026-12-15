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


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    qc_pass_count = fields.Integer(compute='_compute_qc_counts', string='QC Passed',
                                   help='Number of passed quality checks for this product.')
    qc_fail_count = fields.Integer(compute='_compute_qc_counts', string='QC Failed',
                                   help='Number of failed quality checks for this product.')
    inspection_cost = fields.Float(default=0.0,
                                   help='Default inspection cost for this product.')
    labor_cost = fields.Float(default=0.0,
                              help='Default labor cost for inspecting this product.')
    test_cost = fields.Float(default=0.0,
                             help='Default testing cost for this product.')

    def _compute_qc_counts(self):
        """
        Computes the total number of passed and failed quality checks associated
        with all variants of this product template.
        """
        for template in self:
            # Search for all quality checks with a result associated with any variant of this template
            checks = self.env['quality.check'].sudo().search([
                ('product_id.product_tmpl_id', '=', template.id),
                ('result', 'in', ['pass', 'fail'])
            ])
            template.qc_pass_count = len(checks.filtered(lambda c: c.result == 'pass'))
            template.qc_fail_count = len(checks.filtered(lambda c: c.result == 'fail'))

    def _action_view_quality_checks(self, result):
        """Open the quality checks of all variants of this template with the given result."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('advanced_quality_management.action_quality_check')
        action.update({
            'domain': [('product_id.product_tmpl_id', '=', self.id), ('result', '=', result)],
            'context': {'create': False},
        })
        return action

    def action_view_qc_passed(self):
        """
        Redirects the user to a list view of all passed quality checks for this product template.
        """
        return self._action_view_quality_checks('pass')

    def action_view_qc_failed(self):
        """
        Redirects the user to a list view of all failed quality checks for this product template.
        """
        return self._action_view_quality_checks('fail')


class ProductProduct(models.Model):
    _inherit = 'product.product'

    qc_pass_count = fields.Integer(compute='_compute_qc_counts', string='QC Passed',
                                   help='Number of passed quality checks for this variant.')
    qc_fail_count = fields.Integer(compute='_compute_qc_counts', string='QC Failed',
                                   help='Number of failed quality checks for this variant.')

    def _compute_qc_counts(self):
        """Compute the number of passed and failed quality checks of the variant."""

        for product in self:
            # Search for all quality checks with a result associated with this specific product variant
            checks = self.env['quality.check'].sudo().search([
                ('product_id', '=', product.id),
                ('result', 'in', ['pass', 'fail'])
            ])
            product.qc_pass_count = len(checks.filtered(lambda c: c.result == 'pass'))
            product.qc_fail_count = len(checks.filtered(lambda c: c.result == 'fail'))

    def _action_view_quality_checks(self, result):
        """Open the quality checks of this variant with the given result."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('advanced_quality_management.action_quality_check')
        action.update({
            'domain': [('product_id', '=', self.id), ('result', '=', result)],
            'context': {'create': False},
        })
        return action

    def action_view_qc_passed(self):
        """Redirects the user to the passed quality checks of this variant."""
        return self._action_view_quality_checks('pass')

    def action_view_qc_failed(self):
        """Redirects the user to the failed quality checks of this variant."""
        return self._action_view_quality_checks('fail')
