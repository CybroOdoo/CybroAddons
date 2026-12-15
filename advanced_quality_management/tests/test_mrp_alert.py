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
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import AqmCommon


@tagged('post_install', '-at_install', 'aqm')
class TestManufacturingFlow(AqmCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.point_mo = cls.env['quality.point'].create({
            'title': 'Final inspection',
            'picking_type_id': cls.manu_type.id,
            'team_id': cls.team.id,
            'user_id': cls.qc_user.id,
        })
        cls.component = cls.env['product.product'].create({
            'name': 'Raw steel', 'is_storable': True, 'categ_id': cls.other_categ.id})
        cls.bom = cls.env['mrp.bom'].create({
            'product_tmpl_id': cls.product.product_tmpl_id.id,
            'product_qty': 1,
            'bom_line_ids': [Command.create({'product_id': cls.component.id, 'product_qty': 1})],
        })
        cls.env['stock.quant']._update_available_quantity(cls.component, cls.stock_location, 100)

    def _create_mo(self, qty=5):
        mo = self.env['mrp.production'].create({
            'product_id': self.product.id, 'product_qty': qty, 'bom_id': self.bom.id,
            'picking_type_id': self.manu_type.id, 'user_id': self.qc_manager.id,
        })
        mo.action_confirm()
        return mo

    def test_confirm_creates_check(self):
        mo = self._create_mo()
        self.assertEqual(mo.qc_count, 1)
        check = mo.check_ids
        self.assertEqual(check.point_id, self.point_mo)
        self.assertEqual(check.qty_to_check, 5)
        self.assertEqual(mo.action_view_qc()['domain'], [('production_id', '=', mo.id)])

    def test_mo_qr_and_barcode_are_png(self):
        """Regression ISSUE-02: on Odoo 20 the codes were always empty because
        base64 bytes were assigned to the Binary fields."""
        mo = self._create_mo()
        for field in ('mo_qr_code', 'mo_barcode'):
            value = mo[field]
            self.assertTrue(value, f"{field} is empty")
            self.assertTrue(value.content.startswith(b'\x89PNG'), field)
            self.assertTrue(value.mimetype.startswith('image/png'), field)
        # what the form view receives through web_read
        data = mo.web_read({'mo_qr_code': {}, 'mo_barcode': {}})[0]
        self.assertTrue(data['mo_qr_code'] and data['mo_barcode'])

    def test_qr_code_follows_mo_name(self):
        mo = self._create_mo()
        before = mo.mo_qr_code.content
        mo.name = mo.name + '-B'
        self.assertNotEqual(mo.mo_qr_code.content, before)

    def test_mark_done_blocked_until_check_completed(self):
        mo = self._create_mo()
        with self.assertRaises(UserError):
            mo.button_mark_done()

    def test_mark_done_after_pass(self):
        mo = self._create_mo()
        self._run(mo.check_ids, 'pass')
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')
        self.assertEqual(mo.move_finished_ids.location_dest_id, self.stock_location)

    def test_failed_mo_routes_output_to_damaged_and_costs_rework(self):
        mo = self._create_mo()
        check = mo.check_ids
        self._run(check, 'fail')
        failure = self.env['quality.cost.internal.failure'].search([('check_id', '=', check.id)])
        self.assertEqual(failure.failure_type, 'rework')
        self.assertEqual(failure.failed_qty, 5)
        # for MOs the "vendor" is the responsible user's partner
        self.assertEqual(failure.vendor_id, self.qc_manager.partner_id)
        mo.button_mark_done()
        self.assertEqual(mo.state, 'done')
        self.assertEqual(mo.move_finished_ids.location_dest_id.name, 'Damaged')

    def test_scan_mo_reference(self):
        mo = self._create_mo()
        wiz = self.env['quality.scan.qr.wizard'].create({'scanned_code': mo.name, 'mode': 'production'})
        self.assertEqual(wiz.action_process_scan()['res_id'], mo.check_ids.id)


@tagged('post_install', '-at_install', 'aqm')
class TestQualityAlert(AqmCommon):

    def _failed_alert(self, picking=None):
        if picking:
            check = picking.check_ids
        else:
            check = self._create_manual_check()
        check.action_start()
        check.action_fail()
        return check.alert_id

    def test_alert_assign(self):
        alert = self.env['quality.alert'].create({'product_id': self.product.id, 'team_id': self.team.id})
        alert.with_user(self.qc_manager).action_assign()
        self.assertEqual(alert.state, 'assigned')
        self.assertEqual(alert.user_id, self.qc_manager)

    def test_close_requires_resolution(self):
        alert = self._failed_alert()
        with self.assertRaises(UserError):
            alert.action_close()
        alert.resolution = '   '
        with self.assertRaises(UserError):
            alert.action_close()

    def test_close_posts_and_locks(self):
        alert = self._failed_alert()
        alert.resolution = 'Supplier re-trained'
        alert.action_close()
        self.assertEqual(alert.state, 'closed')
        self.assertTrue(any('Supplier re-trained' in (m.body or '') for m in alert.check_id.message_ids))
        with self.assertRaises(UserError):
            alert.priority = '3'

    def test_action_wizard_on_receipt_alert_emails_vendor(self):
        picking = self._create_receipt([(self.product, 3)])
        alert = self._failed_alert(picking)
        before = len(self._mails_to(self.vendor.email))
        action = alert.action_take_action()
        wiz = Form(self.env['quality.alert.action.wizard'].with_context(**action['context']))
        wiz.action_type = 'return'
        wiz = wiz.save()
        wiz.action_confirm()
        self.assertEqual(alert.state, 'action_taken')
        self.assertEqual(alert.action_type, 'return')
        self.assertTrue(alert.completion_date)
        self.assertEqual(len(self._mails_to(self.vendor.email)), before + 1)

    def test_action_wizard_on_mo_alert_emails_internal(self):
        point_mo = self.env['quality.point'].create({
            'title': 'MO', 'picking_type_id': self.manu_type.id, 'team_id': self.team.id})
        mo = self.env['mrp.production'].create({'product_id': self.product.id, 'product_qty': 1,
                                                'picking_type_id': self.manu_type.id})
        mo.action_confirm()
        check = mo.check_ids.filtered(lambda c: c.point_id == point_mo)
        check.action_start()
        check.action_fail()
        wiz = self.env['quality.alert.action.wizard'].create({
            'alert_id': check.alert_id.id, 'action_type': 'scrap', 'user_id': self.qc_user.id})
        wiz.action_confirm()
        self.assertTrue(self._mails_to(self.qc_manager.email))
        self.assertTrue(self._mails_to(self.qc_user.email))
