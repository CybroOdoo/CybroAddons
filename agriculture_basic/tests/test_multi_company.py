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
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMultiCompany(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({'name': 'Second Farm Company'})
        cls.env.user.company_ids += cls.company
        cls.env = cls.env(context={**cls.env.context, 'allowed_company_ids': cls.company.ids})
        cls.farm = cls.env['agriculture.farm'].create({'name': 'Second Farm'})
        cls.crop = cls.env['agriculture.crop'].create({'name': 'Barley'})

    def _cycles(self, count):
        cycles = self.env['agriculture.crop.cycle'].create([{
            'farm_id': self.farm.id, 'crop_id': self.crop.id, 'area': 1,
            'plot_id': self.env['agriculture.plot'].create(
                {'name': f'Plot {index}', 'farm_id': self.farm.id, 'area': 1}).id,
            'date_sowing_planned': '2026-11-01', 'date_harvest_planned': '2027-03-01',
        } for index in range(count)])
        cycles.action_confirm()
        return cycles

    def test_records_of_a_second_company_get_a_number(self):
        cycles = self._cycles(2)
        flock = self.env['agriculture.flock'].create(
            {'farm_id': self.farm.id, 'species': 'goat', 'initial_count': 3})
        self.assertEqual(len(set(cycles.mapped('name'))), 2)
        for name in (*cycles.mapped('name'), flock.name):
            self.assertRegex(name, r'^(CC|FL)/')

    def test_analytic_plan(self):
        plan = self.env.ref('agriculture_basic.analytic_plan_agriculture')
        plan.name = 'Renamed Plan'
        self.assertEqual(self._cycles(1).analytic_account_id.plan_id, plan)

    def test_totals_are_read_together(self):
        cycles = self._cycles(6)
        helper = self.env['agriculture.helper']
        for index, cycle in enumerate(cycles[:5], start=1):
            account = cycle.analytic_account_id
            helper.post_line(account, 'Seed', -10 * index, False, self.company, category='input')
            helper.post_line(account, 'Seed given back', index, False, self.company, category='input')
            helper.post_line(account, 'Sale', 100 * index, False, self.company)
        self.env.flush_all()

        def count_queries(records):
            self.env.invalidate_all()
            records.mapped('name')
            records.analytic_account_id.mapped('root_plan_id.name')
            start = self.cr.sql_log_count
            records.mapped('total_cost')
            return self.cr.sql_log_count - start

        count_queries(cycles)
        self.assertEqual(count_queries(cycles), count_queries(cycles[0]))
        self.assertEqual([(c.total_cost, c.revenue, c.profit) for c in cycles],
                         [(9 * i, 100 * i, 91 * i) for i in range(1, 6)] + [(0, 0, 0)])

    def test_move_reference_follows_the_picking(self):
        warehouse = self.farm.warehouse_id
        product = self.env['product.product'].create({'name': 'Crate', 'is_storable': True})
        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.in_type_id.id,
            'move_ids': [(0, 0, {
                'product_id': product.id, 'product_uom_qty': 1,
                'location_id': self.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': warehouse.lot_stock_id.id})]})
        self.assertEqual(picking.move_ids.reference, picking.name)
        picking.name = 'RENAMED/1'
        self.assertEqual(picking.move_ids.reference, 'RENAMED/1')
