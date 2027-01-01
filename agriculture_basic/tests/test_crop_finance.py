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
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, new_test_user, tagged
from odoo.tools import mute_logger

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class CropFinanceCommon(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('agriculture_basic.group_agri_manager')
        cls.env.user.group_ids += cls.env.ref('agriculture_basic.group_feature_finance')
        cls.produce, cls.seed = cls.env['product.template'].create([
            {'name': 'Wheat', 'agri_type': 'produce', 'is_storable': True, 'list_price': 30, 'standard_price': 8},
            {'name': 'Wheat Seed', 'agri_type': 'seed'},
        ])
        cls.crop = cls.env['agriculture.crop'].create({'name': 'Wheat', 'product_tmpl_id': cls.produce.id})
        cls.farm = cls.env['agriculture.farm'].create({'name': 'Budget Farm'})
        cls.cycle, cls.other_cycle = cls.env['agriculture.crop.cycle'].create([{
            'farm_id': cls.farm.id, 'crop_id': cls.crop.id, 'area': 5, 'planned_yield': 100, 'planned_cost': 900,
            'plot_id': cls.env['agriculture.plot'].create(
                {'name': name, 'farm_id': cls.farm.id, 'area': 5}).id,
            'date_sowing_planned': '2026-11-01', 'date_harvest_planned': '2027-03-01',
        } for name in ('P1', 'P2')])
        (cls.cycle | cls.other_cycle).action_confirm()

    def _budget(self, **planned):
        budget = self.env['agriculture.crop.budget'].create({'cycle_id': self.cycle.id})
        for line in budget.line_ids:
            line.planned = planned.get(line.category, 0)
        return budget

    def _move(self, move_type, product, price, cycle=None):
        return self.env['account.move'].create({
            'move_type': move_type, 'partner_id': self.partner_a.id, 'invoice_date': fields.Date.today(),
            'agri_cycle_id': (cycle or self.cycle).id,
            'invoice_line_ids': [Command.create({
                'product_id': product.product_variant_id.id, 'quantity': 10, 'price_unit': price,
                'tax_ids': [Command.clear()]})],
        })

    def _refresh(self):
        self.env.flush_all()
        self.env.invalidate_all()


@tagged('post_install', '-at_install')
class TestCropFinance(CropFinanceCommon):

    def test_budget_starts_from_the_cycle(self):
        budget = self.env['agriculture.crop.budget'].create({'cycle_id': self.cycle.id})
        self.assertEqual(set(budget.line_ids.mapped('category')),
                         {'input', 'labour', 'equipment', 'irrigation', 'other'})
        self.assertEqual((budget.expected_yield, budget.expected_price), (100, 30))
        self.assertEqual(budget.planned_cost, 900)
        self.assertEqual(self.cycle.planned_cost, 900)
        self.assertEqual(self.cycle.action_open_budget()['res_id'], budget.id)

    def test_budget_form_and_lifecycle(self):
        form = Form(self.env['agriculture.crop.budget'])
        form.cycle_id = self.cycle
        self.assertEqual(form.planned_revenue, 3000)
        with form.line_ids.edit(0) as line:
            line.planned = 500
        budget = form.save()
        self.assertEqual(budget.planned_cost, 1400)
        self.assertEqual(self.cycle.planned_cost, 1400)
        budget.action_approve()
        self.assertEqual(budget.state, 'approved')
        budget.action_close()
        budget.action_draft()
        budget.line_ids.planned = 0
        with self.assertRaises(UserError):
            budget.action_approve()

    def test_one_budget_per_cycle(self):
        self._budget()
        with mute_logger('odoo.sql_db'), self.assertRaises(Exception), self.env.cr.savepoint():
            self.env['agriculture.crop.budget'].create({'cycle_id': self.cycle.id})

    def test_planned_versus_actual(self):
        budget = self._budget(input=1000, labour=500)
        self._move('in_invoice', self.seed, 120).action_post()
        self._move('out_invoice', self.produce, 200).action_post()
        self.env['agriculture.helper'].post_line(
            self.cycle.analytic_account_id, 'Vet', -50, False, self.cycle.company_id, category='medicine')
        self._refresh()
        lines = {line.category: line for line in budget.line_ids}
        self.assertEqual((lines['input'].actual, lines['input'].variance), (1200, 200))
        self.assertAlmostEqual(lines['input'].percent_used, 1.2)
        self.assertEqual(lines['other'].actual, 50, "A cost with no line of its own counts in Other")
        self.assertEqual((budget.planned_cost, budget.planned_revenue, budget.planned_profit), (1500, 3000, 1500))
        self.assertEqual((budget.actual_cost, budget.actual_revenue, budget.actual_profit), (1250, 2000, 750))
        self.assertEqual((budget.cost_variance, budget.revenue_variance, budget.profit_variance),
                         (-250, -1000, -750))
        self.assertFalse(budget.over_budget)

    def test_refunds_net_against_cost_and_revenue(self):
        self._move('in_invoice', self.seed, 100).action_post()
        self._move('in_refund', self.seed, 30).action_post()
        self._move('out_invoice', self.produce, 200).action_post()
        self._move('out_refund', self.produce, 50).action_post()
        self._refresh()
        self.assertEqual((self.cycle.total_cost, self.cycle.revenue, self.cycle.profit), (700, 1500, 800))

    def test_cost_of_goods_sold_is_not_charged_twice(self):
        # a company that chose Odoo's perpetual valuation for its produce
        self.produce.categ_id.property_valuation = 'real_time'
        invoice = self._move('out_invoice', self.produce, 200)
        invoice.action_post()
        self.assertTrue(invoice.line_ids.filtered(lambda line: line.display_type == 'cogs'))
        self._refresh()
        self.assertEqual((self.cycle.total_cost, self.cycle.revenue), (0, 2000))

    def test_cycle_on_a_bill(self):
        account = str(self.cycle.analytic_account_id.id)
        other = str(self.other_cycle.analytic_account_id.id)
        bill = self._move('in_invoice', self.seed, 100)
        with Form(bill) as form:
            form.agri_cycle_id = self.other_cycle
        self.assertEqual(bill.invoice_line_ids.analytic_distribution, {other: 100})
        with Form(bill) as form:
            form.agri_cycle_id = self.cycle
        self.assertEqual(bill.invoice_line_ids.analytic_distribution, {account: 100})
        bill.invoice_line_ids = [Command.create({
            'name': 'Transport', 'quantity': 1, 'price_unit': 40, 'tax_ids': [Command.clear()]})]
        bill.action_post()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 1040)
        self.assertEqual(set(bill.line_ids.analytic_line_ids.mapped('agri_category')), {'input', 'other'})
        self.assertEqual(self.cycle.account_move_count, 1)
        self.assertEqual(self.cycle.action_view_account_moves()['domain'], [('id', 'in', bill.ids)])

    def test_bill_without_a_cycle_is_left_alone(self):
        bill = self._move('in_invoice', self.seed, 100)
        bill.agri_cycle_id = False
        bill.action_post()
        self.assertFalse(bill.invoice_line_ids.analytic_distribution)

    def test_cost_statement(self):
        self._budget(input=1000)
        self._move('in_invoice', self.seed, 100).action_post()
        self._move('out_invoice', self.produce, 200).action_post()
        self._refresh()
        data = self.cycle._get_cost_statement_data()
        self.assertEqual([(cost['amount'], cost['share']) for cost in data['costs']], [(1000, 100)])
        self.assertEqual((data['cost_per_acre'], data['profit_per_acre']), (200, 200))
        self.assertEqual([move['amount'] for move in data['moves']], [1000, 2000])
        html = self.env['ir.actions.report']._render_qweb_html(
            'agriculture_basic.report_cost_statement', self.cycle.ids)[0]
        self.assertIn(self.cycle.name.encode(), html)

    def test_access(self):
        budget = self._budget(input=100)
        user = new_test_user(self.env, login='agri_budget_user',
                             groups='agriculture_basic.group_agri_user,agriculture_basic.group_feature_finance')
        with self.assertRaises(AccessError):
            budget.with_user(user).read(['name'])
        self.farm.user_ids = [Command.link(user.id)]
        self.assertEqual(budget.with_user(user).planned_cost, 100)
        Form(self.cycle.with_user(user))
        Form(budget.with_user(user))
        self.assertEqual(self.cycle.with_user(user)._get_cost_statement_data()['moves'], [])
        with self.assertRaises(AccessError):
            budget.with_user(user).expected_price = 1
