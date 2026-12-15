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
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import AqmCommon


@tagged('post_install', '-at_install', 'aqm')
class TestQualityCheck(AqmCommon):
    """Life-cycle of quality.point / quality.check outside any transfer."""

    # ------------------------------------------------------------ sequences
    def test_sequences(self):
        self.assertTrue(self.point_receipt.name.startswith('QP/'))
        check = self._create_manual_check()
        self.assertTrue(check.name.startswith('QC/'))
        self.assertEqual(check.state, 'draft')

    def test_onchange_point_fills_team_and_user(self):
        other_team = self.env['quality.team'].create({'name': 'Other'})
        with Form(self.env['quality.check']) as f:
            f.product_id = self.product
            f.team_id = other_team
            f.point_id = self.point_receipt
            self.assertEqual(f.team_id, self.team)
            self.assertEqual(f.user_id, self.qc_user)

    # -------------------------------------------------------------- workflow
    def test_assign_sets_current_user(self):
        check = self._create_manual_check(point=False)
        check.with_user(self.qc_manager).action_assign()
        self.assertEqual(check.state, 'assigned')
        self.assertEqual(check.user_id, self.qc_manager)

    def test_assign_keeps_existing_inspector(self):
        check = self._create_manual_check(user_id=self.qc_user_2.id)
        check.action_assign()
        self.assertEqual(check.user_id, self.qc_user_2)

    def test_pass_and_complete_creates_appraisal_cost_from_point(self):
        check = self._run(self._create_manual_check(), 'pass')
        self.assertEqual(check.state, 'completed')
        self.assertEqual(check.result, 'pass')
        self.assertEqual(check.qty_passed, check.qty_to_check)
        self.assertTrue(check.date_completed)
        appraisal = self.env['quality.cost.appraisal'].search([('check_id', '=', check.id)])
        self.assertEqual(len(appraisal), 1)
        self.assertEqual(appraisal.total_cost, 5.0 + 7.0 + 11.0)
        # manual check (no picking / MO) -> vendor falls back to first seller
        self.assertEqual(appraisal.vendor_id, self.vendor)
        self.assertTrue(appraisal.quality_cost_id, "appraisal must be grouped under a CoQ record")

    def test_appraisal_cost_falls_back_to_product_costs(self):
        check = self._run(self._create_manual_check(point=False), 'pass')
        appraisal = self.env['quality.cost.appraisal'].search([('check_id', '=', check.id)])
        self.assertEqual(appraisal.total_cost, 1.0 + 2.0 + 3.0)

    def test_complete_twice_does_not_duplicate_appraisal(self):
        check = self._run(self._create_manual_check(), 'pass')
        check._create_appraisal_cost()
        self.assertEqual(self.env['quality.cost.appraisal'].search_count([('check_id', '=', check.id)]), 1)

    def test_complete_requires_result(self):
        check = self._create_manual_check()
        check.action_start()
        with self.assertRaises(UserError):
            check.action_complete()

    def test_notes_check_requires_notes(self):
        point = self.point_receipt.copy({'title': 'Notes point', 'validation_type': 'notes'})
        check = self._create_manual_check(point=point)
        check.action_start()
        check.action_pass()
        with self.assertRaises(UserError):
            check.action_complete()
        check.notes = 'Looks fine'
        check.action_complete()
        self.assertEqual(check.state, 'completed')

    def test_quantity_split_must_match_total(self):
        check = self._create_manual_check()
        check.action_start()
        check.action_pass()
        check.write({'qty_passed': 0.5, 'qty_failed': 0.0})
        with self.assertRaises(UserError):
            check.action_complete()

    def test_completed_check_is_read_only(self):
        check = self._run(self._create_manual_check(), 'pass')
        with self.assertRaises(UserError):
            check.notes = 'edit after completion'
        # the bypass context used by the module itself still works
        check.with_context(bypass_qc_readonly=True).notes = 'allowed'

    # --------------------------------------------------------- measurement
    def _measurement_point(self, **vals):
        values = {'title': 'Length', 'validation_type': 'measurement',
                  'norm': 10.0, 'tolerance_min': 9.5, 'tolerance_max': 10.5, 'norm_unit': 'mm'}
        values.update(vals)
        return self.point_receipt.copy(values)

    def test_measurement_inside_tolerance_passes(self):
        check = self._create_manual_check(point=self._measurement_point())
        self._run(check, 'pass', measure=10.2)
        self.assertEqual(check.result, 'pass')

    def test_measurement_outside_tolerance_cannot_pass(self):
        check = self._create_manual_check(point=self._measurement_point())
        check.action_start()
        check.measure = 11.0
        with self.assertRaises(UserError):
            check.action_pass()

    def test_measurement_requires_value_on_complete(self):
        check = self._create_manual_check(point=self._measurement_point(tolerance_min=0, tolerance_max=0))
        check.action_start()
        check.action_pass()
        with self.assertRaises(UserError):
            check.action_complete()

    # -------------------------------------------------------------- failure
    def test_fail_creates_alert_and_internal_failure_cost(self):
        check = self._create_manual_check()
        check.action_start()
        check.action_fail()
        self.assertEqual(check.state, 'failed')
        self.assertEqual(check.result, 'fail')
        self.assertEqual(check.qty_failed, check.qty_to_check)
        alert = check.alert_id
        self.assertTrue(alert and alert.name.startswith('QA/'))
        self.assertEqual(alert.priority, '2')
        self.assertEqual(alert.team_id, self.team)
        self.assertEqual(alert.product_id, self.product)
        failure = self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)])
        self.assertEqual(len(failure), 1)
        self.assertEqual(failure.failure_type, 'retesting')
        self.assertEqual(failure.material_loss, 1.0 * self.product.standard_price)
        self.assertEqual(failure.rework_cost, 5.0 + 7.0 + 11.0)

    def test_fail_twice_creates_single_alert(self):
        check = self._create_manual_check()
        check.action_start()
        check.action_fail()
        alert = check.alert_id
        check.action_fail()
        self.assertEqual(check.alert_id, alert)
        self.assertEqual(self.env['quality.alert'].search_count([('check_id', '=', check.id)]), 1)

    # ----------------------------------------------------------- predictions
    def test_prediction_neutral_without_history(self):
        check = self._create_manual_check()
        self.assertEqual(check.prediction_level, 'neutral')
        self.assertEqual(check.predictive_pass_rate, 50.0)

    def test_prediction_laplace_estimate(self):
        for _i in range(3):
            self._run(self._create_manual_check(), 'pass')
        self._run(self._create_manual_check(), 'fail')
        check = self._create_manual_check()
        # (3 + 1) / (4 + 2) = 66.67 %
        self.assertAlmostEqual(check.predictive_pass_rate, 66.67, places=2)
        self.assertAlmostEqual(check.predictive_fail_rate, 33.33, places=2)
        self.assertEqual(check.prediction_level, 'medium_pass')
        self.assertIn('4', check.prediction_basis)
        self.assertIn('Quality Prediction Engine', check.prediction_summary_html)
        self.assertIn('width: 66.7%', check.prediction_summary_html)


@tagged('post_install', '-at_install', 'aqm')
class TestQualityTeamPoint(AqmCommon):

    def test_team_counts_and_actions(self):
        check = self._create_manual_check()
        check.action_start()
        check.action_fail()
        self.team.invalidate_recordset(['check_count', 'alert_count'])
        self.assertEqual(self.team.check_count, 1)
        self.assertEqual(self.team.alert_count, 1)
        self.assertEqual(self.team.action_view_checks()['domain'], [('team_id', '=', self.team.id)])
        self.assertEqual(self.team.action_view_alerts()['res_model'], 'quality.alert')

    def test_point_with_check_cannot_be_deleted(self):
        self._create_manual_check()
        with self.assertRaises(UserError):
            self.point_receipt.unlink()
        self.assertTrue(self.point_receipt.exists())

    def test_point_without_check_can_be_deleted(self):
        point = self.point_receipt.copy({'title': 'Unused point'})
        point.unlink()
        self.assertFalse(point.exists())


@tagged('post_install', '-at_install', 'aqm')
class TestQualityReviewFixes(AqmCommon):
    """Regression tests for the code-review fixes (templates, stat buttons, access)."""

    def test_prediction_card_escapes_names(self):
        """The prediction card is rendered by QWeb: record names are escaped."""
        product = self.product.copy({'name': '<b onmouseover="x()">Bolt</b>'})
        self._run(self._create_manual_check(product=product), 'pass')
        check = self._create_manual_check(product=product)
        self.assertNotIn('<b onmouseover', check.prediction_summary_html)
        self.assertIn('&lt;b', check.prediction_summary_html)

    def test_product_stat_buttons_open_checks(self):
        self._run(self._create_manual_check(), 'pass')
        self._run(self._create_manual_check(), 'fail')
        template = self.product.product_tmpl_id
        for record in (template, self.product):
            for method, result in (('action_view_qc_passed', 'pass'), ('action_view_qc_failed', 'fail')):
                action = getattr(record, method)()
                self.assertEqual(action['res_model'], 'quality.check')
                checks = self.env['quality.check'].search(action['domain'])
                self.assertEqual(len(checks), 1, f'{record._name}.{method}')
                self.assertEqual(checks.result, result)

    def test_failure_mail_is_queued_from_template(self):
        """Vendor mail comes from the template, is queued (not sent inline) and
        never uses a placeholder sender address."""
        picking = self._create_receipt([(self.product, 1)])
        check = picking.check_ids
        check.action_start()
        check.action_fail()
        mail = self._mails_to(self.vendor.email)
        self.assertEqual(len(mail), 1)
        self.assertEqual(mail.state, 'outgoing')
        self.assertIn('Quality Check Failed', mail.subject)
        for placeholder in ('quality_manager@', 'quality_team@', 'quality_system@'):
            self.assertNotIn(placeholder, mail.email_from or '')
        self.assertIn(self.qc_manager.email, mail.email_from, 'sent from the team leader')

    def test_quality_user_reads_coq_but_cannot_edit(self):
        check = self._create_manual_check(user_id=self.qc_user.id).with_user(self.qc_user)
        check.action_start()
        check.action_fail()   # creates the internal failure cost and its CoQ bucket as the user
        coq = self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)]).quality_cost_id
        self.assertTrue(coq)
        coq_as_user = coq.with_user(self.qc_user)
        self.assertTrue(coq_as_user.total_coq)
        with self.assertRaises(AccessError):
            coq_as_user.write({'alert_sent': True})
        with self.assertRaises(AccessError):
            self.env['quality.cost'].with_user(self.qc_user).create({'name': 'manual'})
