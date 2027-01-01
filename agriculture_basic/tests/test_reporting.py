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
from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from .test_crop_finance import CropFinanceCommon


@tagged('post_install', '-at_install')
class TestReporting(CropFinanceCommon):
    """Dashboards and reports on the bills, invoices, harvests and stock of a crop cycle."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('agriculture_basic.group_feature_livestock')
        cls.today = fields.Date.today()
        cls.account = cls.cycle.analytic_account_id
        cls.other_account = cls.other_cycle.analytic_account_id

    def _post_move(self, move_type, product, price, cycle=None, date=None):
        move = self._move(move_type, product, price, cycle)
        if date:
            move.invoice_date = move.date = date
        move.action_post()
        self._refresh()
        return move

    def _harvest(self, **quantities):
        self.cycle.action_start_growing()
        harvest = self.env['agriculture.harvest'].create({
            'cycle_id': self.cycle.id, 'line_ids': [Command.create({
                'grade_id': self.env.ref(f'agriculture_basic.{grade}').id, 'qty': qty,
            }) for grade, qty in quantities.items()]})
        harvest.action_done()
        self._refresh()
        return harvest

    # ------------------------------------------------------------------ #72 and #76
    def test_cost_and_revenue_of_analytic_lines(self):
        self._post_move('in_invoice', self.seed, 40)
        self._post_move('in_refund', self.seed, 5)
        self._post_move('out_invoice', self.produce, 90)
        AnalyticLine = self.env['account.analytic.line']
        domain = self.env.ref('agriculture_basic.action_agri_profitability')._get_action_dict()['domain']
        self.assertIn('agri_cost', domain)
        account, cost, revenue, profit = AnalyticLine._read_group(
            [('agri_unit_account_id', '=', self.account.id), '|', ('agri_cost', '!=', 0), ('agri_revenue', '!=', 0)],
            ['agri_unit_account_id'], ['agri_cost:sum', 'agri_revenue:sum', 'amount:sum'])[0]
        self.assertEqual((account, cost, revenue, profit), (self.account, 350, 900, 550))
        self.assertEqual((self.cycle.total_cost, self.cycle.revenue), (350, 900), "Same figures as the crop cycle")

    def test_lines_without_category_or_moved_to_another_cycle(self):
        AnalyticLine = self.env['account.analytic.line']
        line = AnalyticLine.create({'name': 'By hand', 'amount': -25, **AnalyticLine._agri_account_vals(self.account)})
        self.assertEqual((line.agri_category, line.agri_cost, line.agri_revenue), (False, 25, 0))
        elsewhere = self.env['account.analytic.account'].create({'name': 'Office', 'plan_id': self.account.plan_id.id})
        line.write(AnalyticLine._agri_account_vals(elsewhere))
        self.assertEqual((line.agri_unit_account_id, line.agri_cost), (elsewhere, 0), "Not a farm cost any more")

    def test_reports_leave_out_lines_that_are_not_of_the_farm(self):
        """Lines another app wrote before this module was loaded have no farm figures at all: not zero, but empty."""
        elsewhere = self.env['account.analytic.account'].create({'name': 'Office', 'plan_id': self.account.plan_id.id})
        line = self.env['account.analytic.line'].create({'name': 'Office work', 'amount': -25, 'account_id': elsewhere.id})
        self.env.flush_all()
        self.env.cr.execute("""UPDATE account_analytic_line
            SET agri_unit_account_id = NULL, agri_cost = NULL, agri_revenue = NULL WHERE id = %s""", [line.id])
        self.env.invalidate_all()
        for action in ('action_agri_cost_analysis', 'action_agri_profitability'):
            domain = safe_eval(self.env.ref(f'agriculture_basic.{action}').domain)
            self.assertNotIn(line, self.env['account.analytic.line'].search(domain), action)

    # ------------------------------------------------------------------ #67
    def test_finance_dashboard(self):
        self._post_move('in_invoice', self.seed, 40)
        self._post_move('out_invoice', self.produce, 90)
        self._post_move('in_invoice', self.seed, 7, cycle=self.other_cycle)
        last_year = fields.Date.subtract(self.today, years=1)
        self._post_move('in_invoice', self.seed, 3, date=last_year)
        Dashboard = self.env['agriculture.finance.dashboard']
        data = Dashboard.get_data(farm_id=self.farm.id)
        self.assertEqual((data['cost'], data['revenue'], data['profit']), (470, 900, 430))
        self.assertAlmostEqual(data['margin'], 47.78, 2)
        self.assertEqual([(row['key'], row['amount']) for row in data['categories']], [('input', 470)])
        self.assertEqual([(row['id'], row['profit']) for row in data['units']['lines']],
                         [(self.account.id, 500), (self.other_account.id, -70)])
        self.assertEqual(len(data['timeline']), 12)
        month = data['timeline'][self.today.month - 1]
        self.assertEqual((month['cost'], month['revenue']), (470, 900))
        data = Dashboard.get_data(farm_id=self.farm.id, date=last_year)
        self.assertEqual((data['cost'], data['revenue'], data['margin']), (30, 0, False))
        data = Dashboard.get_data(farm_id=self.farm.id, period='all')
        self.assertEqual([(row['cost'], row['revenue']) for row in data['timeline']], [(30, 0), (470, 900)])
        data = Dashboard.get_data(farm_id=self.farm.id, period='month')
        self.assertEqual((data['cost'], data['timeline']), (470, []))
        data = Dashboard.get_data(farm_id=self.farm.id, period='quarter')
        self.assertEqual((data['cost'], len(data['timeline'])), (470, 3))
        data = Dashboard.get_data(farm_id=self.farm.id, plot_id=self.other_cycle.plot_id.id)
        self.assertEqual((data['cost'], data['units']['count']), (70, 1))
        empty_farm = self.env['agriculture.farm'].create({'name': 'Empty Farm'})
        data = Dashboard.get_data(farm_id=empty_farm.id, period='all')
        self.assertEqual((data['cost'], data['timeline'], data['units']['count']), (0, [], 0))

    def test_finance_dashboard_is_for_managers(self):
        user = new_test_user(self.env, 'finance_user', 'agriculture_basic.group_agri_user')
        with self.assertRaises(AccessError):
            self.env['agriculture.finance.dashboard'].with_user(user).get_data()

    # ------------------------------------------------------------------ #68
    def test_inventory_dashboard(self):
        self._harvest(grade_a=40, grade_reject=5)
        feed = self.env['product.product'].create({'name': 'Test Feed', 'agri_type': 'feed', 'is_storable': True})
        product = self.produce.product_variant_id
        Dashboard = self.env['agriculture.inventory.dashboard']
        data = Dashboard.get_data(farm_id=self.farm.id)
        self.assertEqual([(row['id'], row['quantity'], row['value']) for row in data['products']['lines']],
                         [(product.id, 40, 320)], "The waste is not received")
        self.assertEqual((data['product_count'], data['value'], data['negative_count']), (1, 320, 0))
        self.assertEqual([(row['key'], row['count'], row['value']) for row in data['types']], [('produce', 1, 320)])
        self.assertEqual([(row['label'], row['value']) for row in data['places']], [('Budget Farm', 320)])
        self.assertNotIn(product.id, [row['id'] for row in data['out_of_stock']['lines']])
        self.assertGreaterEqual(data['out_of_stock']['count'], 1)
        # what lies outside the farm warehouses shows when every farm is chosen
        main = self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id), ('id', '!=', self.farm.warehouse_id.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(feed, main.lot_stock_id, 12)
        self.env.invalidate_all()
        self.assertIn(feed.id, [row['id'] for row in Dashboard.get_data()['products']['lines']])
        self.assertNotIn(feed.id, [row['id'] for row in Dashboard.get_data(farm_id=self.farm.id)['products']['lines']])
        self.env['stock.quant']._update_available_quantity(feed, self.farm.warehouse_id.lot_stock_id, -2)
        self.env.invalidate_all()
        data = Dashboard.get_data(farm_id=self.farm.id)
        self.assertEqual((data['negative_count'], data['products']['lines'][0]['id']), (1, feed.id))

    def test_inventory_dashboard_of_a_farm_user(self):
        self._harvest(grade_a=40)
        user = new_test_user(self.env, 'stock_user', 'agriculture_basic.group_agri_user')
        Dashboard = self.env['agriculture.inventory.dashboard'].with_user(user)
        data = Dashboard.get_data()
        self.assertEqual((data['farms'], data['product_count'], data['places']), ([], 0, []))
        self.farm.user_ids += user
        data = Dashboard.get_data()
        self.assertEqual((data['product_count'], data['show_value'], data['value']), (1, False, 0))
        self.assertEqual({row['value'] for row in data['products']['lines'] + data['types'] + data['places']}, {0})

    # ------------------------------------------------------------------ #73
    def test_harvest_yield_analysis(self):
        harvest = self._harvest(grade_a=40, grade_reject=5)
        rows = self.env['agriculture.harvest.line']._read_group(
            [('state', '=', 'done'), ('cycle_id', '=', self.cycle.id)], ['crop_id', 'plot_id', 'date:month'], ['qty:sum'])
        self.assertEqual([(crop, plot, qty) for crop, plot, _date, qty in rows],
                         [(self.crop, self.cycle.plot_id, 45)])
        self.assertEqual(harvest.line_ids.farm_id, self.farm)
        self.assertEqual((self.cycle.yield_per_acre, self.cycle.harvest_uom_id), (8, self.produce.uom_id))
        user = new_test_user(self.env, 'yield_user', 'agriculture_basic.group_agri_user')
        lines = self.env['agriculture.harvest.line'].with_user(user)
        self.assertFalse(lines.search([('cycle_id', '=', self.cycle.id)]))

    # ------------------------------------------------------------------ #77
    def test_bills_and_invoices(self):
        bill = self._post_move('in_invoice', self.seed, 40)
        invoice = self._post_move('out_invoice', self.produce, 90, cycle=self.other_cycle)
        self.assertEqual(bill.agri_unit_account_id, self.account)
        self.assertEqual(invoice.agri_unit_account_id, self.other_account)
        office = self._move('in_invoice', self.seed, 1)
        office.agri_cycle_id = False
        office.invoice_line_ids.analytic_distribution = False
        self.assertFalse(office.agri_unit_account_id)
        action = self.env['ir.actions.act_window']._for_xml_id('agriculture_basic.action_agri_moves')
        found = self.env['account.move'].search(safe_eval(action['domain']))
        self.assertEqual(found & (bill | invoice | office), bill | invoice)
