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
from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user


class AqmCommon(TransactionCase):
    """Shared fixtures for the Advanced Quality Management test-suite.

    Builds: users for every role, a quality team, a vendor / customer, a
    product category with two storable products, and quality points on the
    receipt, delivery and manufacturing operation types of the main warehouse.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Keep the outgoing mail queue clean & deterministic: mail.mail.send()
        # is called synchronously by the module, the test mail server mock in
        # TransactionCase swallows the actual SMTP call.
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))

        cls.warehouse = cls.env.ref('stock.warehouse0')
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.supplier_location = cls.env.ref('stock.stock_location_suppliers')
        cls.customer_location = cls.env.ref('stock.stock_location_customers')
        cls.receipt_type = cls.warehouse.in_type_id
        cls.delivery_type = cls.warehouse.out_type_id
        cls.manu_type = cls.warehouse.manu_type_id

        # no_reset_password: do not send auth_signup invitation mails for test users
        no_mail = {'no_reset_password': True}
        grp_user = 'advanced_quality_management.group_quality_user'
        grp_mgr = 'advanced_quality_management.group_quality_manager'
        cls.qc_manager = new_test_user(
            cls.env, context=no_mail, login='aqm_manager', email='qc.manager@example.com',
            groups=f'base.group_user,stock.group_stock_manager,mrp.group_mrp_manager,{grp_mgr}')
        cls.qc_user = new_test_user(
            cls.env, context=no_mail, login='aqm_user', email='qc.user@example.com',
            groups=f'base.group_user,stock.group_stock_user,{grp_user}')
        cls.qc_user_2 = new_test_user(
            cls.env, context=no_mail, login='aqm_user2', email='qc.user2@example.com',
            groups=f'base.group_user,stock.group_stock_user,{grp_user}')
        # a warehouse operator that has NOT been given any quality rights
        cls.stock_only_user = new_test_user(
            cls.env, context=no_mail, login='aqm_stock_only', email='stock.only@example.com',
            groups='base.group_user,stock.group_stock_user')
        cls.sales_user = new_test_user(
            cls.env, context=no_mail, login='aqm_sales', email='sales@example.com',
            groups='base.group_user,sales_team.group_sale_salesman')

        cls.team = cls.env['quality.team'].create({
            'name': 'Incoming Inspection',
            'user_id': cls.qc_manager.id,
            'member_ids': [Command.set([cls.qc_user.id, cls.qc_user_2.id])],
        })

        cls.vendor = cls.env['res.partner'].create({
            'name': 'Acme Supplies', 'email': 'vendor@acme.example.com', 'is_company': True})
        cls.customer = cls.env['res.partner'].create({
            'name': 'Happy Customer', 'email': 'customer@example.com', 'is_company': True})

        cls.categ = cls.env['product.category'].create({'name': 'QC Inspected'})
        cls.other_categ = cls.env['product.category'].create({'name': 'Not Inspected'})
        cls.product = cls.env['product.product'].create({
            'name': 'Steel Bolt', 'is_storable': True, 'categ_id': cls.categ.id,
            'standard_price': 10.0, 'list_price': 25.0, 'barcode': 'AQM-BOLT-001',
            'inspection_cost': 1.0, 'labor_cost': 2.0, 'test_cost': 3.0,
            'seller_ids': [Command.create({'partner_id': cls.vendor.id, 'price': 9.0})],
        })
        cls.product_2 = cls.env['product.product'].create({
            'name': 'Steel Nut', 'is_storable': True, 'categ_id': cls.categ.id,
            'standard_price': 4.0, 'list_price': 8.0,
        })
        cls.product_uninspected = cls.env['product.product'].create({
            'name': 'Cardboard Box', 'is_storable': True, 'categ_id': cls.other_categ.id,
            'standard_price': 1.0,
        })

        cls.point_receipt = cls.env['quality.point'].create({
            'title': 'Receipt visual inspection',
            'picking_type_id': cls.receipt_type.id,
            'product_categ_ids': [Command.set(cls.categ.ids)],
            'team_id': cls.team.id,
            'user_id': cls.qc_user.id,
            'validation_type': 'pass_fail',
            'inspection_cost': 5.0, 'labor_cost': 7.0, 'test_cost': 11.0,
        })

    # ------------------------------------------------------------------ helpers
    @classmethod
    def _create_receipt(cls, lines, partner=None, confirm=True):
        """lines: list of (product, qty)"""
        picking = cls.env['stock.picking'].create({
            'picking_type_id': cls.receipt_type.id,
            'partner_id': (partner or cls.vendor).id,
            'location_id': cls.supplier_location.id,
            'location_dest_id': cls.stock_location.id,
            'move_ids': [Command.create({
                'product_id': product.id,
                'product_uom_qty': qty,
                'location_id': cls.supplier_location.id,
                'location_dest_id': cls.stock_location.id,
            }) for product, qty in lines],
        })
        if confirm:
            picking.action_confirm()
        return picking

    @classmethod
    def _create_manual_check(cls, product=None, point=None, **vals):
        values = {
            'product_id': (product or cls.product).id,
            'team_id': cls.team.id,
            'point_id': (point or cls.point_receipt).id if point is not False else False,
        }
        values.update(vals)
        return cls.env['quality.check'].create(values)

    @staticmethod
    def _run(check, result, qty_passed=None, qty_failed=None, **extra):
        """Drive a check through start -> pass/fail -> complete."""
        check.action_start()
        if extra:
            check.write(extra)
        if result == 'pass':
            check.action_pass()
        else:
            check.action_fail()
        if qty_passed is not None or qty_failed is not None:
            check.write({'qty_passed': qty_passed or 0.0, 'qty_failed': qty_failed or 0.0})
        check.action_complete()
        return check

    def _mails_to(self, email):
        return self.env['mail.mail'].sudo().search([('email_to', 'ilike', email)])
