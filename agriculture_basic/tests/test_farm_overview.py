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
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestFarmOverview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a company of its own, so that other farms of the database do not count
        cls.company = cls.env['res.company'].create({'name': 'Overview Company'})
        cls.env.user.company_ids += cls.company
        cls.env.user.company_id = cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.today = fields.Date.today()
        product = cls.env['product.template'].create({'name': 'Maize', 'agri_type': 'produce', 'is_storable': True})
        cls.crop = cls.env['agriculture.crop'].create({'name': 'Maize', 'product_tmpl_id': product.id})
        cls.farm_a, cls.farm_b = cls.env['agriculture.farm'].create([{'name': 'Farm A'}, {'name': 'Farm B'}])
        cls.plots = cls.env['agriculture.plot'].create([
            {'name': 'A1', 'farm_id': cls.farm_a.id, 'area': 5},
            {'name': 'A2', 'farm_id': cls.farm_a.id, 'area': 3},
            {'name': 'B1', 'farm_id': cls.farm_b.id, 'area': 2},
        ])
        cls.late, cls.later, cls.far = [cls._cycle(plot, days) for plot, days in zip(cls.plots, (-3, 10, 90))]

    @classmethod
    def _cycle(cls, plot, days):
        cycle = cls.env['agriculture.crop.cycle'].create({
            'farm_id': plot.farm_id.id, 'plot_id': plot.id, 'crop_id': cls.crop.id, 'area': plot.area,
            'date_sowing_planned': cls.today - timedelta(days=60),
            'date_harvest_planned': cls.today + timedelta(days=days)})
        cycle.action_confirm()
        return cycle

    def _data(self, farm=None, user=None, **filters):
        model = self.env['agriculture.farm.overview']
        return (model.with_user(user) if user else model).get_data(
            farm_id=farm.id if farm else False, **filters)

    def _post(self, account, amount, date=None):
        self.env['account.analytic.line'].create({
            'name': 'Line', 'amount': amount, 'date': date or self.today, 'company_id': self.company.id,
            'agri_category': 'other' if amount < 0 else 'revenue',
            **self.env['account.analytic.line']._agri_account_vals(account)})

    def test_land_and_cycles(self):
        self.late.action_start_growing()
        self.plots[1].state = 'maintenance'
        data = self._data()
        self.assertEqual((data['farm_count'], data['land']['plot_count'], data['land']['area']), (2, 3, 10))
        self.assertEqual((data['land']['area_used'], data['land']['plots_used'], data['land']['plots_free']), (10, 3, 0))
        self.assertEqual((data['cycles']['open_count'], data['cycles']['growing_count']), (3, 1))
        data = self._data(self.farm_b)
        self.assertEqual((data['farm_id'], data['farm_count'], data['land']['area']), (self.farm_b.id, 1, 2))
        self.assertEqual(len(data['farms']), 2, "The other farms stay in the filter")

    def test_harvests_due(self):
        due = self._data()['harvests_due']
        self.assertEqual((due['count'], due['late_count']), (2, 1))
        self.assertEqual([(line['id'], line['days']) for line in due['lines']],
                         [(self.late.id, -3), (self.later.id, 10)])

    def test_harvested(self):
        self.late.action_start_growing()
        harvests = self.env['agriculture.harvest'].create([{
            'cycle_id': self.late.id, 'date': date,
            'line_ids': [(0, 0, {'grade_id': self.env.ref('agriculture_basic.' + grade).id, 'qty': qty})
                         for grade, qty in (('grade_a', 40), ('grade_reject', 5))],
        } for date in (self.today, self.today - timedelta(days=400), self.today)])
        harvests[:2].action_done()
        self.assertEqual([(line['crop'], line['quantity'], line['count']) for line in self._data()['harvested']],
                         [('Maize', 40, 1)], "Only done harvests of this year, without the waste")

    def test_finance(self):
        self._post(self.late.analytic_account_id, -300)
        self._post(self.late.analytic_account_id, 500)
        self._post(self.far.analytic_account_id, -50)
        self._post(self.late.analytic_account_id, -999, self.today - timedelta(days=400))
        self.assertEqual(self._data()['finance'], {'cost': 350, 'revenue': 500, 'profit': 150})
        self.assertEqual(self._data(self.farm_b)['finance'], {'cost': 50, 'revenue': 0, 'profit': -50})

    def test_filters(self):
        product = self.env['product.template'].create({'name': 'Mango', 'agri_type': 'produce', 'is_storable': True})
        mango = self.env['agriculture.crop'].create(
            {'name': 'Mango', 'product_tmpl_id': product.id, 'crop_type': 'perennial'})
        plot = self.env['agriculture.plot'].create({'name': 'A3', 'farm_id': self.farm_a.id, 'area': 4})
        cycle = self.env['agriculture.crop.cycle'].create({
            'farm_id': self.farm_a.id, 'plot_id': plot.id, 'crop_id': mango.id, 'area': 4,
            'date_sowing_planned': self.today, 'date_harvest_planned': self.today + timedelta(days=200)})
        cycle.action_confirm()
        self._post(cycle.analytic_account_id, -70)
        self._post(self.late.analytic_account_id, -30)
        self.env['agriculture.field.activity'].create([{
            'name': 'Weeding', 'cycle_id': activity_cycle.id, 'date_planned': self.today - timedelta(days=days),
            'type_id': self.env.ref('agriculture_basic.activity_type_weeding').id,
        } for activity_cycle, days in ((cycle, 2), (self.late, 0))])
        data = self._data()
        self.assertEqual((data['finance']['cost'], data['activities']), (100, {'open_count': 2, 'late_count': 1}))
        self.assertEqual(data['plots'], [], "The plots follow once a farm is chosen")
        for filters in ({'crop_id': mango.id}, {'crop_type': 'perennial'},
                        {'farm_id': self.farm_a.id, 'plot_id': plot.id}):
            data = self._data(**filters) if 'farm_id' not in filters else self._data(self.farm_a, plot_id=plot.id)
            self.assertEqual((data['finance']['cost'], data['cycles']['open_count'], data['land']['area_used']),
                             (70, 1, 4), filters)
            self.assertEqual(data['activities'], {'open_count': 1, 'late_count': 1})
            self.assertFalse(data['livestock'], "Animals have no crop and no plot")
        # choices that do not fit together are dropped
        data = self._data(self.farm_b, plot_id=plot.id)
        self.assertEqual((data['plot_id'], data['finance']['cost']), (False, 0))
        data = self._data(crop_id=mango.id, crop_type='seasonal')
        self.assertEqual((data['crop_id'], data['finance']['cost']), (False, 30))

    def test_periods(self):
        def period(key, date=False):
            return self._data(period=key, date=date)['period']
        month = period('month', '2026-12-22')
        self.assertEqual((month['label'], month['start'], month['end']), ('December 2026', '2026-12-01', '2026-12-31'))
        self.assertEqual((month['previous'], month['next']), ('2026-11-01', '2027-01-01'))
        quarter = period('quarter', '2026-12-22')
        self.assertEqual((quarter['label'], quarter['start'], quarter['next']), ('Q4 2026', '2026-10-01', '2027-01-01'))
        self.assertEqual(period('year')['label'], str(self.today.year))
        self.assertTrue(period('year')['is_current'])
        self.assertFalse(period('all')['start'])
        self._post(self.late.analytic_account_id, -30, self.today - timedelta(days=400))
        self.assertEqual(self._data()['finance']['cost'], 0)
        self.assertEqual(self._data(period='all')['finance']['cost'], 30)
        self.assertEqual(self._data(period='month', date=self.today - timedelta(days=400))['finance']['cost'], 30)

    def test_livestock_follows_its_feature(self):
        flocks = self.env['agriculture.flock'].create([
            {'farm_id': self.farm_a.id, 'species': 'goat', 'initial_count': 10},
            {'farm_id': self.farm_a.id, 'species': 'goat', 'initial_count': 99},
        ])
        flocks[0].action_start()
        self._post(flocks[0].analytic_account_id, -20)
        groups = 'agriculture_basic.group_agri_manager'
        without = new_test_user(self.env, 'overview_off', groups, company_id=self.company.id)
        feature = self.env.ref('agriculture_basic.group_feature_livestock')
        self.env.ref('agriculture_basic.group_agri_viewer').implied_ids -= feature
        self.assertFalse(self._data(user=without)['livestock'])
        without.group_ids += feature
        data = self._data(user=without)
        self.assertEqual((data['livestock']['batch_count'], data['livestock']['animal_count']), (1, 10))
        self.assertEqual(data['finance']['cost'], 20)

    def test_farm_user_only_sees_assigned_farms(self):
        user = new_test_user(self.env, 'overview_user', 'agriculture_basic.group_agri_viewer',
                             company_id=self.company.id)
        self.assertEqual(self._data(user=user)['farms'], [])
        self.farm_b.user_ids += user
        self._post(self.late.analytic_account_id, -300)
        self._post(self.far.analytic_account_id, -50)
        for farm in (None, self.farm_a):
            data = self._data(farm, user)
            self.assertEqual([farm['id'] for farm in data['farms']], self.farm_b.ids)
            self.assertEqual((data['land']['area'], data['finance']['cost']), (2, 50))
        outsider = new_test_user(self.env, 'overview_outsider', 'base.group_user', company_id=self.company.id)
        with self.assertRaises(AccessError):
            self._data(user=outsider)
