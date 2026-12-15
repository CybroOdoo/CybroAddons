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
import base64
import io
from datetime import date

from freezegun import freeze_time

from odoo.tests import tagged

from .common import AqmCommon


@tagged('post_install', '-at_install', 'aqm')
class TestCostOfQuality(AqmCommon):

    def test_prevention_cost_grouped_per_product_and_month(self):
        Prev = self.env['quality.cost.prevention']
        p1 = Prev.create({'name': 'Training', 'product_id': self.product.id,
                          'cost_amount': 100, 'date': date(2026, 5, 3)})
        p2 = Prev.create({'name': 'Audit', 'product_id': self.product.id,
                          'cost_amount': 50, 'date': date(2026, 5, 20)})
        p3 = Prev.create({'name': 'Audit', 'product_id': self.product.id,
                          'cost_amount': 30, 'date': date(2026, 6, 2)})
        self.assertEqual(p1.quality_cost_id, p2.quality_cost_id)
        self.assertNotEqual(p1.quality_cost_id, p3.quality_cost_id)
        coq = p1.quality_cost_id
        self.assertTrue(coq.name.startswith('COQ/'))
        self.assertEqual(coq.prevention_cost, 150)
        self.assertEqual(coq.total_coq, 150)
        self.assertEqual(coq.prevention_cost_name, 'Training, Audit')

    def test_prevention_cost_moves_parent_when_date_changes(self):
        prev = self.env['quality.cost.prevention'].create({
            'name': 'Training', 'product_id': self.product.id, 'cost_amount': 100, 'date': date(2026, 5, 3)})
        old_parent = prev.quality_cost_id
        prev.date = date(2026, 7, 1)
        self.assertNotEqual(prev.quality_cost_id, old_parent)
        self.assertEqual(old_parent.prevention_cost, 0)
        self.assertEqual(prev.quality_cost_id.prevention_cost, 100)

    def test_totals_sum_all_four_categories(self):
        check = self._create_manual_check()
        check.action_start()
        check.action_fail()
        check.action_complete()
        coq = self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)]).quality_cost_id
        appraisal = self.env['quality.cost.appraisal'].search([('check_id', '=', check.id)])
        self.assertEqual(appraisal.quality_cost_id, coq, "same product/vendor/month -> same CoQ bucket")
        self.assertEqual(coq.appraisal_cost, 23.0)
        self.assertEqual(coq.internal_failure_cost, 10.0 + 23.0)
        self.assertEqual(coq.total_coq, coq.prevention_cost + coq.appraisal_cost +
                         coq.internal_failure_cost + coq.external_failure_cost)

    def test_threshold_alert_sent_once(self):
        self.env['ir.config_parameter'].sudo().set_str('advanced_quality_management.coq_alert_threshold', '100')
        prev = self.env['quality.cost.prevention'].create({
            'name': 'Big audit', 'product_id': self.product.id, 'cost_amount': 500})
        coq = prev.quality_cost_id
        self.env.flush_all()  # stored totals are recomputed at flush (end of request)
        self.assertEqual(coq.total_coq, 500)
        self.assertTrue(coq.alert_sent)
        mails = self._mails_to(self.qc_manager.email).filtered(lambda m: 'High Cost of Quality' in m.subject)
        self.assertEqual(len(mails), 1)
        self.env['quality.cost.prevention'].create({
            'name': 'Another', 'product_id': self.product.id, 'cost_amount': 500})
        self.env.flush_all()
        mails = self._mails_to(self.qc_manager.email).filtered(lambda m: 'High Cost of Quality' in m.subject)
        self.assertEqual(len(mails), 1)

    def test_monthly_report_cron(self):
        with freeze_time('2026-05-15'):
            self.env['quality.cost.prevention'].create({
                'name': 'Training', 'product_id': self.product.id, 'cost_amount': 42})
        with freeze_time('2026-06-01'):
            self.env['quality.cost'].action_send_monthly_quality_report()
        mail = self._mails_to(self.qc_manager.email).filtered(lambda m: 'Monthly Cost of Quality' in m.subject)
        self.assertEqual(len(mail), 1)
        self.assertIn('May 2026', mail.subject)
        self.assertIn('42', mail.body_html)


@tagged('post_install', '-at_install', 'aqm')
class TestDashboards(AqmCommon):

    def test_quality_dashboard_kpis(self):
        self._run(self._create_manual_check(), 'pass')
        self._run(self._create_manual_check(), 'pass')
        self._run(self._create_manual_check(), 'fail')
        data = self.env['quality.check'].get_dashboard_data('Today')
        self.assertEqual(data['total_checks'], 3)
        self.assertEqual(data['passed_checks'], 2)
        self.assertEqual(data['failed_checks'], 1)
        self.assertEqual(data['pass_rate'], 66.67)
        self.assertEqual(data['open_alerts'], 1)
        self.assertEqual(data['product_defects']['labels'], ['Steel Bolt'])
        team_idx = data['team_performance']['labels'].index(self.team.name)
        self.assertEqual(data['team_performance']['datasets'][0]['data'][team_idx], 2)

    def test_quality_dashboard_all_filters_run(self):
        for value in ('Today', 'This week', 'This month', 'All'):
            self.assertIn('total_checks', self.env['quality.check'].get_dashboard_data(value))
        data = self.env['quality.check'].get_dashboard_data('Custom Date', '2026-01-01', '2026-12-31')
        self.assertIn('pass_rate', data)

    def test_coq_dashboard_without_company_filter(self):
        self.env['quality.cost.prevention'].create({
            'name': 'Training', 'product_id': self.product.id, 'cost_amount': 100})
        for period in ('Today', 'This week', 'This month', 'This quarter', 'This year', False):
            data = self.env['quality.cost'].get_coq_dashboard_data(period=period)
            self.assertEqual(data['prevention_cost'], 100, period)
        data = self.env['quality.cost'].get_coq_dashboard_data(product_id=self.product.id)
        self.assertEqual(data['product_quality_cost']['labels'], [self.product.display_name])
        self.assertEqual(len(data['monthly_coq_trend']['labels']), 6)
        filters = self.env['quality.cost'].get_coq_dashboard_filters()
        self.assertIn(self.product.id, [p['id'] for p in filters['products']])
        self.assertIn(self.env.company.id, [c['id'] for c in filters['companies']])

    def test_coq_excel_export(self):
        self.env['quality.cost.prevention'].create({
            'name': 'Training', 'product_id': self.product.id, 'cost_amount': 100})
        res = self.env['quality.cost'].export_coq_excel(period='This year')
        self.assertTrue(res['filename'].endswith('.xlsx'))
        raw = base64.b64decode(res['file'])
        self.assertTrue(raw.startswith(b'PK'), "xlsx is a zip container")
        try:
            import openpyxl
        except ImportError:
            return
        wb = openpyxl.load_workbook(io.BytesIO(raw))
        self.assertEqual(wb.active['B9'].value, 100)
