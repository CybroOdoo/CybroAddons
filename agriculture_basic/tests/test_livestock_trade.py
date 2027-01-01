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
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestLivestockTrade(AccountTestInvoicingCommon):

    def test_buy_sell_and_revenue(self):
        for xmlid in ('agriculture_basic.group_agri_manager', 'sales_team.group_sale_manager',
                      'purchase.group_purchase_manager', 'stock.group_stock_manager'):
            self.env.user.group_ids += self.env.ref(xmlid)
        farm = self.env['agriculture.farm'].create({'name': 'Trade Farm'})
        flock = self.env['agriculture.flock'].create({'farm_id': farm.id, 'species': 'goat'})
        goat, eggs = self.env['product.product'].create([
            {'name': 'Goat', 'type': 'consu', 'is_storable': True, 'agri_type': 'livestock',
             'purchase_method': 'receive', 'invoice_policy': 'order'},
            {'name': 'Eggs', 'type': 'consu', 'agri_type': 'produce', 'invoice_policy': 'order'},
        ])

        purchase = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({
                'product_id': goat.id, 'product_qty': 10, 'price_unit': 100, 'agri_flock_id': flock.id})],
        })
        purchase.button_confirm()
        self.assertEqual(flock.state, 'running')
        self.assertEqual(flock.current_count, 0)
        purchase.picking_ids.move_ids.write({'quantity': 10, 'picked': True})
        purchase.picking_ids._action_done()
        self.assertEqual(flock.current_count, 10)

        sale = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [
                Command.create({'product_id': goat.id, 'product_uom_qty': 4, 'price_unit': 150,
                                'agri_flock_id': flock.id}),
                Command.create({'product_id': eggs.id, 'product_uom_qty': 30, 'price_unit': 2,
                                'agri_flock_id': flock.id}),
            ],
        })
        sale.action_confirm()
        move = sale.picking_ids.move_ids.filtered(lambda m: m.product_id == goat)
        move.write({'quantity': 4, 'picked': True})
        sale.picking_ids._action_done()
        self.assertEqual(flock.current_count, 6)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(goat, farm.warehouse_id.lot_stock_id), 6)

        sale._create_invoices().action_post()
        flock.invalidate_recordset()
        self.assertEqual(flock.revenue, 660)

        purchase.action_create_invoice()
        invoice = purchase.invoice_ids
        invoice.invoice_date = '2026-12-01'
        invoice.action_post()
        flock.invalidate_recordset()
        self.assertEqual(flock.total_cost, 1000)

        oversell = sale.copy({'order_line': [Command.create({
            'product_id': goat.id, 'product_uom_qty': 7, 'agri_flock_id': flock.id})]})
        with self.assertRaises(UserError):
            oversell.action_confirm()
