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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Plan scenarios 1, 3, 4, 5 and 6 on real business apps. Each test skips itself when its app is not installed."""
from odoo import Command
from odoo.tests import tagged

from .common import ApprovalCommon


class AppsCommon(ApprovalCommon):

    def need(self, model, *groups):
        if model not in self.env:
            self.skipTest('%s is not installed' % model)
        for user in (self.requester, self.approver, self.director):
            user.group_ids = [Command.link(self.env.ref(group).id) for group in groups]

    def product(self, **vals):
        return self.env['product.product'].create({'name': 'amc product', 'list_price': 100.0, **vals})


@tagged('post_install', '-at_install')
class TestBusinessApps(AppsCommon):

    def order(self, price):
        product = self.product()
        return self.env['sale.order'].create({
            'partner_id': self.partner('Customer').id, 'user_id': self.requester.id,
            'order_line': [Command.create({'product_id': product.id, 'product_uom_qty': 1, 'price_unit': price,
                                           'tax_ids': False})]})

    def test_sale_order_two_levels_and_list(self):
        self.need('sale.order', 'sales_team.group_sale_salesman_all_leads')
        options = dict(self.env['approval.management.flow'].with_user(self.admin).get_button_options(
            self.env['ir.model']._get('sale.order').id))
        self.assertIn('Confirm', options.get('method:action_confirm', ''))
        flow = self.make_flow(key='method:action_confirm', model='sale.order',
                              domain="[('amount_total', '>', 5000)]", levels=[
                                  self.level(name='Manager', sequence=1),
                                  self.level(self.director, name='Director', sequence=2,
                                             domain="[('amount_total', '>', 10000)]")])
        self.assertIn('amount_total', flow.key_field_ids.mapped('name'))
        small, medium, large = self.order(100), self.order(6000), self.order(20000)
        self.call(self.requester, small + medium + large, 'action_confirm')
        self.assertEqual(small.state, 'sale')
        self.assertEqual((medium + large).mapped('state'), ['draft', 'draft'])
        self.approve(self.requests_of(medium), self.approver)
        self.assertEqual(medium.state, 'sale')
        request = self.requests_of(large)
        self.approve(request, self.approver)
        self.approve(request, self.director)
        self.assertEqual(large.state, 'sale')

    def test_sale_confirm_from_action_menu(self):
        self.need('sale.order', 'sales_team.group_sale_salesman_all_leads')
        self.make_flow(key='method:action_confirm', model='sale.order')
        actions = self.env['ir.actions.server'].search([
            ('binding_model_id.model', '=', 'sale.order'), ('state', '=', 'code'),
            ('code', 'like', 'action_confirm(')])
        action = actions[:1] or self._server_action(
            'Confirm Orders', 'records.action_confirm()', model='sale.order')
        order = self.order(50)
        self.run_action(self.requester, action, order)
        self.assertEqual(order.state, 'draft')
        self.assertTrue(self.requests_of(order))

    def test_purchase_everyone_reject_and_click_again(self):
        self.need('purchase.order', 'purchase.group_purchase_user')
        self.make_flow(key='method:button_confirm', model='purchase.order',
                       levels=[self.level(self.approver + self.director, approval_type='all')])
        product = self.product()
        order = self.env['purchase.order'].create({
            'partner_id': self.partner('Vendor').id, 'order_line': [Command.create({
                'product_id': product.id, 'product_qty': 1, 'price_unit': 10.0, 'tax_ids': False})]})
        self.call(self.requester, order, 'button_confirm')
        self.assertEqual(order.state, 'draft')
        self.decide(self.requests_of(order), self.approver)
        self.assertEqual(order.state, 'draft')
        self.call(self.requester, order, 'button_confirm')
        request = self.requests_of(order)[-1]
        self.approve(request, self.approver)
        self.assertEqual(order.state, 'draft')
        self.approve(request, self.director)
        self.assertIn(order.state, ('purchase', 'done'))

    def test_vendor_bill_change_restarts(self):
        self.need('account.move', 'account.group_account_invoice')
        if not self.env['account.journal'].search_count([
            ('type', '=', 'purchase'), ('company_id', '=', self.env.company.id)]):
            self.env['account.chart.template'].try_loading('generic_coa', self.env.company, install_demo=False)
        self.make_flow(key='method:action_post', model='account.move',
                       levels=[self.level(sequence=1), self.level(self.director, sequence=2)])
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.partner('Vendor').id, 'invoice_date': '2026-12-01',
            'invoice_line_ids': [Command.create({
                'name': 'line', 'quantity': 1, 'price_unit': 10.0, 'tax_ids': False})]})
        self.call(self.requester, bill, 'action_post')
        self.assertEqual(bill.state, 'draft')
        request = self.requests_of(bill)
        self.approve(request, self.approver)
        bill.invoice_line_ids.price_unit = 99.0
        self.approve(request, self.director)
        self.assertEqual(bill.state, 'draft')
        self.assertEqual(self.lines(request).mapped('state'), ['pending', 'waiting'])
        self.approve(request, self.approver)
        self.approve(request, self.director)
        self.assertEqual(bill.state, 'posted')

    def test_transfer_backorder_question(self):
        self.need('stock.picking', 'stock.group_stock_user')
        self.make_flow(key='method:button_validate', model='stock.picking')
        warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        product = self.product(is_storable=True)
        picking_type = warehouse.in_type_id
        picking_type.create_backorder = 'ask'
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': warehouse.lot_stock_id.id,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': 5,
                'location_id': self.env.ref('stock.stock_location_suppliers').id,
                'location_dest_id': warehouse.lot_stock_id.id})]})
        picking.action_confirm()
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        self.call(self.requester, picking, 'button_validate')
        request = self.requests_of(picking)
        self.approve(request, self.approver)
        self.assertEqual(request.run_state, 'question', request.run_message)
        self.assertNotEqual(picking.state, 'done')
        answer = self.call(self.requester, picking, 'button_validate')
        self.assertEqual(answer.get('res_model'), 'stock.backorder.confirmation')
        wizard = self.env['stock.backorder.confirmation'].with_user(self.requester).with_context(
            answer['context']).create({})
        wizard.with_context(button_validate_picking_ids=picking.ids).process()
        self.assertEqual(picking.state, 'done')
