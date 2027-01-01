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
from odoo import Command
from odoo.tests import tagged

from .test_crop_finance import CropFinanceCommon


@tagged('post_install', '-at_install')
class TestAnalyticOnly(CropFinanceCommon):

    def test_whole_season_posts_no_entry(self):
        """Seed bought, used up and the crop harvested: the cost is on the cycle, the ledger has only the bill."""
        seed = self.env['product.product'].create({'name': 'Rice Seed', 'agri_type': 'seed', 'is_storable': True})
        self.assertEqual((seed.categ_id.agri_farm_code, seed.cost_method), ('inputs', 'average'))
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id, 'picking_type_id': self.farm.warehouse_id.in_type_id.id,
            'order_line': [Command.create({
                'product_id': seed.id, 'product_qty': 20, 'price_unit': 5, 'tax_ids': [Command.clear()]})]})
        order.button_confirm()
        order.picking_ids.button_validate()
        self.assertEqual(seed.standard_price, 5)
        entries = self.env['account.move'].search_count([])
        activity = self.env['agriculture.field.activity'].create({
            'name': 'Sow', 'cycle_id': self.cycle.id,
            'type_id': self.env.ref('agriculture_basic.activity_type_sowing').id,
            'input_ids': [Command.create({'product_id': seed.id, 'quantity': 8})]})
        activity.action_done()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 40)
        harvest = self.env['agriculture.harvest'].create({
            'cycle_id': self.cycle.id, 'line_ids': [Command.create({
                'grade_id': self.env.ref('agriculture_basic.grade_a').id, 'qty': 50})]})
        harvest.action_done()
        self._refresh()
        self.assertEqual(self.cycle.total_cost, 40)
        lines = self.env['account.analytic.line'].search(
            [('auto_account_id', '=', self.cycle.analytic_account_id.id)])
        self.assertEqual((lines.agri_category, lines.amount), ('input', -40))
        self.assertFalse(lines.move_line_id)
        self.assertEqual(self.env['account.move'].search_count([]), entries)

    def test_new_company_and_chosen_category(self):
        category = self.env['product.category'].create({'name': 'My Seeds'})
        chosen = self.env['product.template'].create(
            {'name': 'Oats', 'agri_type': 'seed', 'is_storable': True, 'categ_id': category.id})
        self.assertEqual(chosen.categ_id, category)
        company = self.env['res.company'].create({'name': 'Second Farm Company'})
        self.assertEqual(self.produce.categ_id.with_company(company).property_cost_method, 'average')
