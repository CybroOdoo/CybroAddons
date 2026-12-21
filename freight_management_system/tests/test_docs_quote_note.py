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
from datetime import timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Date, Datetime
from odoo.tests import tagged

from .common import move_to_stage
from .test_customer_docs import PDF_B64, TestCustomerDocs



@tagged('post_install', '-at_install')
class TestDocsQuoteNote(TestCustomerDocs):
    """The documents line on the quotation, and the Verified gate on the customer's acceptance."""

    def _quote(self, shipment):
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        quote.action_freight_select()  # the carrier is booked once the customer accepts
        shipment.action_freight_create_customer_quote()
        return shipment.freight_sale_id

    def _notes(self, order):
        return order.order_line.filtered('freight_docs_note')

    def test_note_line_follows_date_and_documents(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        due = Date.today() + timedelta(days=3)
        shipment.scheduled_date = Datetime.now() + timedelta(days=10)
        shipment.freight_docs_due_date = due
        order = self._quote(shipment)
        notes = self._notes(order)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes.display_type, 'line_note')
        self.assertIn("Commercial Invoice, Packing List", notes.name)
        self.assertIn("Documents required from you by", notes.name)
        shipment.freight_docs_due_date = due + timedelta(days=1)
        notes = self._notes(order)
        self.assertEqual(len(notes), 1)
        self.assertIn(shipment._freight_docs_for_customer()['due'], notes.name)
        # no border to cross any more (the route is locked, so write past the lock): nothing is required
        shipment.with_context(freight_route_edit_ok=True).partner_id = self.delivery_us
        self.assertFalse(self._notes(order))

    def test_send_blocked_without_date(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        self._quote(shipment)
        with self.assertRaises(UserError):
            shipment.action_freight_send_customer_quote()

    def test_accept_does_not_need_the_documents_but_the_pickup_does(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        order = self._quote(shipment)
        shipment.action_freight_customer_accepted()  # the papers are not needed to accept
        self.assertEqual(order.state, 'sale')
        self.assertTrue(shipment._freight_outstanding_customer_docs())
        move_to_stage(shipment, 'confirmed')
        with self.assertRaisesRegex(UserError, "Commercial Invoice.*missing|before the pickup"):
            shipment.write({'freight_stage': 'picked_up'})
        # no border to cross any more (the route is locked, so write past the lock): nothing is required
        shipment.with_context(freight_route_edit_ok=True).partner_id = self.delivery_us
        self.assertFalse(shipment._freight_outstanding_customer_docs())
        shipment.write({'freight_stage': 'picked_up'})

    def test_console_warns_about_missing_documents_before_the_carrier_is_confirmed(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        self._quote(shipment)
        shipment.action_freight_customer_accepted()
        data = self.env['stock.picking'].freight_console_read(shipment.id)
        self.assertTrue(any('Commercial Invoice' in doc for doc in data['docs_outstanding']))
        self.assertTrue(shipment.freight_customer_docs_alert, "the form shows the same warning")
        # no border to cross any more (the route is locked, so write past the lock): nothing is required
        shipment.with_context(freight_route_edit_ok=True).partner_id = self.delivery_us
        data = self.env['stock.picking'].freight_console_read(shipment.id)
        self.assertEqual(data['docs_outstanding'], [])

    def test_separate_upload_link_mail(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        action = shipment.action_freight_send_docs_request()
        template = self.env.ref('freight_management_system.mail_template_freight_docs_request')
        self.assertEqual(action['context']['default_template_id'], template.id)
        body = template._render_field('body_html', shipment.ids)[shipment.id]
        self.assertIn('/freight/docs/%s/' % shipment.id, body)
        self.assertIn("Commercial Invoice", body)
        self.assertIn('/freight/docs/', shipment.freight_console_docs_link(shipment.id))
        # no border to cross any more (the route is locked, so write past the lock): nothing is required
        shipment.with_context(freight_route_edit_ok=True).partner_id = self.delivery_us
        with self.assertRaises(UserError):
            shipment.action_freight_send_docs_request()

    def test_domestic_india_documents(self):
        india = self.env.ref('base.in')
        self.pickup.country_id = india
        self.delivery_us.country_id = india
        shipment = self._make_shipment(mode='ftl', cross_border=False)
        self.assertTrue(shipment.freight_domestic_docs)
        self.assertEqual(shipment._freight_required_customer_kinds(), ['ti', 'ei', 'pl', 'ew', 'lr'])
        labels = [d['label'] for d in shipment.freight_docs_data['docs']]
        self.assertEqual(labels, ["Tax Invoice / Delivery Challan", "E-invoice (IRN / QR)", "Packing List", "E-way Bill",
                          "Lorry Receipt / Consignment Note"])
        shipment.freight_console_customer_doc_upload(shipment.id, 'ew', 'ewb.pdf', PDF_B64)
        self.assertEqual(shipment.freight_ew_check_state, 'pending')
        self.assertIn("E-way Bill (to verify)", shipment._freight_outstanding_customer_docs())
        shipment.freight_console_customer_doc_verify(shipment.id, 'ew', True)
        self.assertEqual(shipment.freight_ew_check_state, 'verified')
        # abroad: the customs pair, not the domestic ones
        self.assertNotIn('ti', self._make_shipment(mode='ocean', cross_border=True)._freight_required_customer_kinds())

    def test_the_note_follows_every_change_of_the_required_documents(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        shipment.scheduled_date = Datetime.now() + timedelta(days=10)
        shipment.freight_docs_due_date = Date.today() + timedelta(days=3)
        order = self._quote(shipment)
        self.assertNotIn("Shipping Bill", self._notes(order).name)
        shipment.freight_customs_by = 'client'  # their own broker files it: we want a copy
        self.assertIn("Shipping Bill", self._notes(order).name)
        shipment.freight_customs_by = 'broker'
        self.assertNotIn("Shipping Bill", self._notes(order).name)
        # an import: the Bill of Entry follows the import side only
        shipment.freight_direction = 'import'
        shipment.freight_customs_by = 'client'
        self.assertNotIn("Bill of Entry", self._notes(order).name)
        shipment.freight_import_customs_by = 'client'
        self.assertIn("Bill of Entry", self._notes(order).name)


@tagged('post_install', '-at_install')
class TestPrepaymentBeforeDispatch(TestCustomerDocs):
    """When the customer pays before shipping, the cargo leaves only after the payment is registered."""

    def _booked(self):
        shipment = self._make_shipment(mode='ftl', cross_border=False)
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        quote.freight_quote_amount = 1000.0
        # select -> the customer accepts -> the selected carrier is booked
        quote.action_freight_select()
        shipment.action_freight_create_customer_quote()
        shipment.action_freight_customer_accepted()
        self.assertEqual(shipment.freight_stage, 'booked')
        return shipment

    def test_pay_now_blocks_pickup_until_paid(self):
        shipment = self._booked()
        shipment.freight_payment_option = 'now'
        self.assertTrue(shipment._freight_prepayment_blocker())
        shipment.freight_console_set_stage(shipment.id, 'confirmed')
        with self.assertRaises(UserError):
            shipment.freight_console_set_stage(shipment.id, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'confirmed')
        shipment.action_freight_create_invoice()
        invoice = shipment.freight_invoice_ids.filtered(lambda m: m.move_type == 'out_invoice')
        invoice.action_post()
        self.assertIn("not paid", shipment._freight_prepayment_blocker())
        with self.assertRaises(UserError):
            shipment.freight_console_set_stage(shipment.id, 'picked_up')
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create({}).action_create_payments()
        self.assertFalse(shipment._freight_prepayment_blocker())
        shipment.freight_console_set_stage(shipment.id, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'picked_up')

    def test_pay_on_delivery_never_blocks(self):
        shipment = self._booked()
        shipment.freight_payment_option = 'delivery'
        self.assertFalse(shipment._freight_prepayment_blocker())
        shipment.freight_console_set_stage(shipment.id, 'confirmed')
        shipment.freight_console_set_stage(shipment.id, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'picked_up')

    def test_manager_override_needs_a_reason_and_is_manager_only(self):
        shipment = self._booked()
        shipment.freight_payment_option = 'now'
        clerk = self.env['res.users'].create({
            'name': 'Clerk', 'login': 'prepay_clerk', 'group_ids': [(6, 0, [self.env.ref('stock.group_stock_user').id])]})
        with self.assertRaises(UserError):
            shipment.with_user(clerk).action_freight_prepay_override()
        with self.assertRaises(UserError):
            shipment.with_user(clerk).freight_prepay_override_apply("trusted customer")
        with self.assertRaises(UserError):
            shipment.with_user(self.env.ref('base.user_admin')).write({'freight_prepay_override': True})  # not via the wizard
        wizard = self.env['freight.prepay.override.wizard'].create({'picking_id': shipment.id, 'reason': 'ok'})
        with self.assertRaises(UserError):
            wizard.action_confirm()  # reason too short
        wizard.reason = "Long-standing customer, payment promised on Friday"
        wizard.action_confirm()
        self.assertTrue(shipment.freight_prepay_override)
        self.assertEqual(shipment.freight_prepay_override_by, self.env.user)
        self.assertIn("Friday", shipment.freight_prepay_override_reason)
        self.assertFalse(shipment._freight_prepayment_blocker())
        shipment.freight_console_set_stage(shipment.id, 'confirmed')
        shipment.freight_console_set_stage(shipment.id, 'picked_up')
        self.assertEqual(shipment.freight_stage, 'picked_up')


@tagged('post_install', '-at_install')
class TestFreightValidations(TestCustomerDocs):
    """Validation rules, the leg sequence and the filters of the shipment search."""

    def test_amount_rules(self):
        shipment = self._make_shipment(mode='ftl', cross_border=False)
        with self.assertRaises(ValidationError):
            shipment.freight_advance_percent = 150
        with self.assertRaises(ValidationError):
            shipment.freight_customs_fee = -1
        with self.assertRaises(ValidationError):
            shipment.freight_customer_budget = -5
        with self.assertRaises(ValidationError):
            self.env['freight.surcharge'].create({
                'picking_id': shipment.id, 'amount': -10,
                'product_id': self.env.ref('freight_management_system.product_charge_fuel').id})

    def test_rejected_document_needs_a_reason_and_days_cannot_be_negative(self):
        shipment = self._make_shipment(mode='ocean', cross_border=True)
        with self.assertRaises(ValidationError):
            self.env['freight.document.check'].create({'picking_id': shipment.id, 'kind': 'ci', 'state': 'rejected'})
        shipment.action_freight_request_quotes()
        quote = shipment.freight_quote_ids[:1]
        with self.assertRaises(ValidationError):
            quote.freight_transit_days = -1

    def test_every_leg_gets_a_reference(self):
        shipment = self._make_shipment(mode='intermodal', cross_border=True)
        legs = self.env['freight.leg'].create([
            {'picking_id': shipment.id, 'mode': 'ftl'}, {'picking_id': shipment.id, 'mode': 'ocean'}])
        refs = legs.mapped('reference')
        self.assertTrue(all(ref.startswith('LEG/') for ref in refs))
        self.assertEqual(len(set(refs)), 2)

    def test_search_filters_work(self):
        Picking = self.env['stock.picking']
        view = self.env.ref('freight_management_system.view_freight_shipment_search')
        names = set(__import__('re').findall(r'filter name="(\w+)"', view.arch))
        for name in ('dangerous', 'needs_customs', 'quotation_sent', 'docs_due', 'pays_before', 'to_invoice'):
            self.assertIn(name, names)
        Picking.search([('freight_billing_status', '=', 'to_invoice'), ('freight_prepay_override', '=', False)])
        Picking._read_group([('is_freight', '=', True)], ['freight_billing_status', 'freight_cargo_type'], ['__count'])
