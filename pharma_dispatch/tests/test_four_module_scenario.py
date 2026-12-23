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
"""The four-module scenario, end to end.

Distribution (licences, FEFO, deliveries per temperature class, labels, CoA),
Cold Chain (cold-room excursion, temperature hold, deviation), Dispatch
(shipment, transporter, logger, cold box, transit excursion) and Returns &
Recall (proof of delivery, returns quarantine, complaint, recall) working on
the same products, batches and customers without manual workarounds.

Each expectation of the scenario is a sub-test: a failing one is reported and
the story carries on, so one run lists everything that does not work yet.
"""
import base64
import unittest
from datetime import timedelta
from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .common import PharmaDispatchCommon

SCENARIO_MODULES = ('pharma_distribution', 'pharma_cold_chain',
                    'pharma_dispatch', 'pharma_returns_recall')
DUMMY_FILE = base64.b64encode(b'%PDF-1.4 licence').decode()


@tagged('post_install', '-at_install', 'pharma_scenario')
class TestFourModuleScenario(PharmaDispatchCommon):
    """End-to-end scenario across Distribution, Cold Chain, Dispatch and
    Returns & Recall (skipped unless all four are installed)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        modules = cls.env['ir.module.module'].search([
            ('name', 'in', SCENARIO_MODULES), ('state', '=', 'installed')])
        if len(modules) != len(SCENARIO_MODULES):
            raise unittest.SkipTest('needs %s installed' % ', '.join(SCENARIO_MODULES))
        env, ref = cls.env, cls.env.ref
        today = fields.Date.today()
        company = env.company
        # QA also handles stock, sales returns and credit notes.
        cls.qa_user.group_ids += ref('stock.group_stock_user') + ref('account.group_account_invoice')

        # ---- Storage: Ambient, two cold rooms, a temperature hold area ----
        # Several storage locations: internal transfers (used to move stock
        # to Temperature Hold) are only active with Storage Locations on.
        env['res.config.settings'].create({'group_stock_multi_locations': True}).execute()
        cold = cls.cold_class
        cls.hold_loc = env['stock.location'].create({
            'name': 'Temperature Hold', 'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id,
            'pharma_is_temperature_hold': True})
        company.pharma_temperature_hold_location_id = cls.hold_loc
        cold.pharma_hold_location_id = cls.hold_loc
        cls.room_a = env['stock.location'].create({
            'name': 'Cold Room A', 'usage': 'internal', 'location_id': cls.stock.id,
            'storage_category_id': cold.id})
        cls.room_b = env['stock.location'].create({
            'name': 'Cold Room B', 'usage': 'internal', 'location_id': cls.stock.id,
            'storage_category_id': cold.id})
        cls.returns_quarantine = env['stock.location'].create({
            'name': 'Returns Quarantine', 'usage': 'internal',
            'location_id': cls.warehouse.view_location_id.id})
        company.pharma_returns_quarantine_location_id = cls.returns_quarantine

        # ---- Licence scopes and products ----
        cls.scope_general = ref('pharma_distribution.license_scope_general')
        cls.scope_cold = ref('pharma_distribution.license_scope_cold_chain')
        cls.scope_controlled = ref('pharma_distribution.license_scope_schedule_x')
        fefo_categ = env['product.category'].create({
            'name': 'FEFO medicines', 'removal_strategy_id': ref('product_expiry.removal_fefo').id})
        Product = env['product.product']
        common = {'is_storable': True, 'tracking': 'lot', 'use_expiration_date': True,
                  'categ_id': fefo_categ.id, 'invoice_policy': 'order', 'lst_price': 2.0}
        cls.paracetamol = Product.create(dict(
            common, name='Paracetamol 500 mg',
            storage_category_id=cls.ambient_class.id, license_scope_id=cls.scope_general.id))
        cls.insulin = Product.create(dict(
            common, name='Insulin', lst_price=25.0,
            storage_category_id=cold.id, license_scope_id=cls.scope_cold.id))
        # Stable up to 10 °C, shipped in Cold.
        cls.vaccine = Product.create(dict(
            common, name='Vaccine X', lst_price=30.0,
            storage_category_id=cold.id, license_scope_id=cls.scope_cold.id,
            is_storage=True, min_temperature=2.0, max_temperature=10.0,
            pharma_temp_min=2.0, pharma_temp_max=10.0))
        cls.tramadol = Product.create(dict(
            common, name='Tramadol 50 mg',
            storage_category_id=cls.ambient_class.id, license_scope_id=cls.scope_controlled.id))

        # ---- Batches ----
        def batch(product, name, months, status, quants):
            lot = env['stock.lot'].create({
                'name': name, 'product_id': product.id,
                'expiration_date': fields.Datetime.now() + relativedelta(months=months)})
            lot.lot_status = status
            for location, qty in quants:
                env['stock.quant']._update_available_quantity(product, location, qty, lot_id=lot)
            return lot
        cls.para_8m = batch(cls.paracetamol, 'PARA-8M', 8, 'released', [(cls.stock, 600)])
        cls.para_14m = batch(cls.paracetamol, 'PARA-14M', 14, 'released', [(cls.stock, 1000)])
        # Expires first, but only Approved: never delivered.
        cls.para_approved = batch(cls.paracetamol, 'PARA-APP', 4, 'approved', [(cls.stock, 1000)])
        cls.insulin_lot = batch(cls.insulin, 'INS-01', 12, 'released',
                                [(cls.room_a, 100), (cls.room_b, 100)])
        cls.vaccine_lot = batch(cls.vaccine, 'VACX-01', 12, 'released', [(cls.room_a, 100)])
        cls.tramadol_lot = batch(cls.tramadol, 'TRAM-01', 12, 'released', [(cls.stock, 100)])

        # ---- Customers ----
        def customer(name, ctype, scopes, email):
            vals = {'name': name, 'customer_type': ctype, 'email': email,
                    'license_scope_ids': [Command.set(scopes.ids)]}
            if ctype == 'pharmacy':
                vals.update({
                    'pharmacy_license_no': 'DL-%s' % name[:4], 'pharmacy_license_file': DUMMY_FILE,
                    'pharmacy_license_expiry': today + relativedelta(years=1),
                    'pharmacist_name': 'Pharmacist %s' % name, 'pharmacist_reg_no': 'REG-%s' % name[:4],
                    'pharmacist_cert_file': DUMMY_FILE,
                    'pharmacist_cert_expiry': today + relativedelta(years=1)})
            else:
                vals.update({'hospital_reg_no': 'CE-%s' % name[:4], 'hospital_license_file': DUMMY_FILE,
                             'hospital_license_expiry': today + relativedelta(years=1),
                             'hospital_drug_permit_no': 'HDP-%s' % name[:4],
                             'hospital_drug_permit_file': DUMMY_FILE,
                             'hospital_drug_permit_expiry': today + relativedelta(years=1),
                             'req_hospital_permit': False})
            record = env['customer'].create(vals)
            record.action_send_request()
            record.action_receive_documents()
            record.action_approve()
            return record
        cls.city = customer('City Pharmacy', 'pharmacy', cls.scope_general + cls.scope_cold,
                            'orders@citypharmacy.test')
        cls.metro = customer('Metro Hospital', 'hospital',
                             cls.scope_general + cls.scope_cold + cls.scope_controlled,
                             'pharmacy@metrohospital.test')
        cls.care = customer('Care Medicals', 'pharmacy', cls.scope_general, 'care@caremedicals.test')
        cls.care.write({'pharmacy_license_expiry': today - relativedelta(days=1)})
        cls.care._compute_license_status()

        # ---- Dispatch: a logger whose calibration is overdue ----
        cls.logger_overdue = env['maintenance.equipment'].create({
            'name': 'Overdue Logger', 'category_id': cls.logger.category_id.id,
            'calibration_required': True})

        # ---- Cold room monitoring ----
        room_logger = env['maintenance.equipment'].create({
            'name': 'Cold Room A sensor', 'pharma_logger_type': 'fixed_sensor'})
        cls.point_a = env['pharma.cold.monitoring.point'].create({
            'name': 'Cold Room A', 'code': 'CR-A', 'point_type': 'cold_room',
            'location_id': cls.room_a.id, 'logger_id': room_logger.id,
            'reading_mode': 'sensor', 'expected_interval_min': 15})
        cls.point_b = env['pharma.cold.monitoring.point'].create({
            'name': 'Cold Room B', 'code': 'CR-B', 'point_type': 'cold_room',
            'location_id': cls.room_b.id, 'reading_mode': 'manual', 'expected_interval_min': 15})

    def setUp(self):
        super().setUp()
        # Sales, accounting and set-up run as the administrator; dispatch
        # steps as the pharma operator; QA decisions as the QA user.
        self.admin = self.env(user=self.env.ref('base.user_admin'),
                              context=dict(self.env.context, pharma_no_auto_shipment=False))
        self.env = self.admin

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _order(self, customer, lines):
        return self.env['sale.order'].create({
            'partner_id': customer.partner_id.id,
            'order_line': [Command.create({'product_id': p.id, 'product_uom_qty': q})
                           for p, q in lines]})

    def _reserved(self, picking, product):
        """{lot name: reserved qty} for ``product`` on ``picking``."""
        result = {}
        for line in picking.move_line_ids.filtered(lambda row: row.product_id == product):
            result[line.lot_id.name] = result.get(line.lot_id.name, 0) + line.quantity
        return result

    def _pack(self, picking, package_type):
        package = self.env['stock.package'].create({
            'name': 'PK-%s-%s' % (picking.id, package_type.id), 'package_type_id': package_type.id})
        picking.move_line_ids.filtered('quantity').result_package_id = package
        return package

    def _render(self, report_xmlid, records):
        html, _ = self.env['ir.actions.report']._render_qweb_html(report_xmlid, records.ids)
        return html.decode() if isinstance(html, bytes) else html

    def _csv(self, start, minutes, step, value, time_col='Time', temp_col='Temperature'):
        rows = ['%s,%s' % (time_col, temp_col)]
        for offset in range(0, minutes + 1, step):
            rows.append('%s,%s' % (fields.Datetime.to_string(start + timedelta(minutes=offset)), value))
        return '\n'.join(rows).encode()

    # ------------------------------------------------------------------
    # The scenario
    # ------------------------------------------------------------------
    def test_scenario(self):
        env = self.env
        now = fields.Datetime.now().replace(microsecond=0)

        # 1. Cold room A stays above 8 °C for 2 hours: only the Insulin in
        #    that room goes to Temperature Hold, and a deviation is raised.
        wizard = env['pharma.cold.reading.import.wizard'].create({
            'point_id': self.point_a.id,
            'file': base64.b64encode(self._csv(now - timedelta(hours=2), 120, 15, 9.0)).decode(),
            'filename': 'cold_room_a.csv'})
        wizard.action_import()
        excursion = self.point_a.excursion_ids
        Quant = env['stock.quant']
        with self.subTest('cold room excursion: only Insulin of room A held'):
            self.assertEqual(len(excursion), 1)
            self.assertEqual(excursion.hold_line_ids.product_id, self.insulin)
            self.assertEqual(Quant._get_available_quantity(self.insulin, self.room_a, self.insulin_lot), 0)
            self.assertEqual(Quant._get_available_quantity(self.insulin, self.hold_loc, self.insulin_lot), 100)
            self.assertEqual(Quant._get_available_quantity(self.insulin, self.room_b, self.insulin_lot), 100)
            self.assertEqual(Quant._get_available_quantity(self.vaccine, self.room_a, self.vaccine_lot), 100)
            self.assertFalse(self.point_b.excursion_ids)
        with self.subTest('cold room excursion raises a deviation'):
            self.assertTrue(excursion.deviation_id)
            self.assertEqual(excursion.deviation_id.stage, 'storage')

        # 2. Expired licence and controlled drug without licence are blocked.
        with self.subTest('order for Care Medicals (expired licence) is blocked'):
            with self.assertRaisesRegex(ValidationError, 'Expired'):
                with self.env.cr.savepoint():
                    self._order(self.care, [(self.paracetamol, 10)]).action_confirm()
        with self.subTest('Tramadol for City Pharmacy is blocked'):
            with self.assertRaisesRegex(ValidationError, 'license scope'):
                with self.env.cr.savepoint():
                    self._order(self.city, [(self.tramadol, 5)])
        with self.subTest('Metro Hospital may order Tramadol'):
            with self.env.cr.savepoint():
                self._order(self.metro, [(self.tramadol, 5)]).action_confirm()

        # 3. City Pharmacy's order: FEFO, released batches only, two deliveries.
        order = self._order(self.city, [(self.paracetamol, 1000), (self.insulin, 100),
                                        (self.vaccine, 50)])
        order.action_confirm()
        pickings = order.picking_ids
        ambient = pickings.filtered(lambda p: self.paracetamol in p.move_ids.product_id)
        cold = pickings.filtered(lambda p: self.insulin in p.move_ids.product_id)
        with self.subTest('two deliveries: Ambient and Cold (Vaccine X in Cold)'):
            self.assertEqual(len(pickings), 2)
            self.assertEqual(ambient.move_ids.product_id, self.paracetamol)
            self.assertEqual(cold.move_ids.product_id, self.insulin + self.vaccine)
            self.assertEqual(ambient.pharma_storage_class_id, self.ambient_class)
            self.assertEqual(cold.pharma_storage_class_id, self.cold_class)
        with self.subTest('FEFO: 8-month batch first, then 14-month; never the Approved one'):
            self.assertEqual(self._reserved(ambient, self.paracetamol),
                             {'PARA-8M': 600, 'PARA-14M': 400})
        with self.subTest('held Insulin is never reserved'):
            self.assertEqual(self._reserved(cold, self.insulin), {'INS-01': 100})
            self.assertEqual(cold.move_line_ids.filtered(
                lambda row: row.product_id == self.insulin).location_id, self.room_b)
        with self.subTest('Vaccine X reserved from its released batch'):
            self.assertEqual(self._reserved(cold, self.vaccine), {'VACX-01': 50})

        invoice = order._create_invoices()
        invoice.action_post()

        # 4. Packing: both deliveries land in one shipment automatically.
        ambient_box = self._pack(ambient, self.carton_type)
        cold_box = self._pack(cold, self.carton_type)  # not a cold box yet
        shipment = ambient.pharma_shipment_id
        with self.subTest('both packed deliveries join one shipment automatically'):
            self.assertTrue(shipment)
            self.assertEqual(cold.pharma_shipment_id, shipment)
            self.assertTrue(shipment.auto_created)

        # Labels and CoA.
        with self.subTest('labels show batch, expiry and storage condition'):
            # The barcode image is not checked: stub it, so the test does not
            # depend on reportlab's optional PNG backend.
            with patch.object(type(env['ir.actions.report']), 'barcode',
                              lambda *args, **kwargs: b''):
                label = self._render('stock.action_report_package_barcode', ambient_box + cold_box)
            for lot in (self.para_8m, self.para_14m, self.insulin_lot, self.vaccine_lot):
                self.assertIn(lot.name, label)
            self.assertIn(self.vaccine.storage_condition_display, label)
            self.assertIn(fields.Date.to_string(self.para_8m.expiration_date.date())[:4], label)
        with self.subTest('CoA available for every batch of the deliveries'):
            self.assertEqual(ambient.coa_count, 2)
            self.assertEqual(cold.coa_count, 2)

        # 5. Only a qualified transporter, a calibrated logger and an approved
        #    cold box are accepted.
        operator_shipment = shipment.with_user(self.operator)
        delivery_cold = shipment.delivery_ids.filtered('is_cold_chain')
        base_vals = self._dispatch_vals(shipment)
        with self.subTest('unqualified transporter refused'):
            with self.assertRaisesRegex(UserError, 'transport contract'):
                with self.env.cr.savepoint():
                    operator_shipment.write(dict(base_vals, transporter_id=self.bad_carrier.id,
                                                 driver_ids=[Command.set(self.other_driver.ids)]))
                    delivery_cold.logger_ids = self.logger
                    operator_shipment.action_ready()
        with self.subTest('cold delivery in a plain carton refused'):
            with self.assertRaisesRegex(UserError, 'cold box'):
                with self.env.cr.savepoint():
                    operator_shipment.write(base_vals)
                    delivery_cold.logger_ids = self.logger
                    operator_shipment.action_ready()
        self._pack(cold, self.box_type)
        with self.subTest('logger with overdue calibration refused'):
            self.assertEqual(self.logger_overdue.calibration_state, 'overdue')
            with self.assertRaisesRegex(UserError, 'calibrat'):
                with self.env.cr.savepoint():
                    operator_shipment.write(base_vals)
                    delivery_cold.logger_ids = self.logger_overdue
                    self._ready_to_dispatch(operator_shipment)
                    operator_shipment.action_dispatch()
        operator_shipment.write(base_vals)
        delivery_cold.logger_ids = self.logger
        self.env = self.env(user=self.operator)
        self._ready_to_dispatch(operator_shipment)
        operator_shipment.action_dispatch()
        operator_shipment.action_in_transit()
        self.env = self.admin
        with self.subTest('shipment in transit, deliveries validated'):
            self.assertEqual(shipment.state, 'in_transit')
            self.assertEqual(set((ambient + cold).mapped('state')), {'done'})
        with self.subTest('CoA of every batch attached to the deliveries'):
            attachments = env['ir.attachment'].search([
                ('res_model', '=', 'stock.picking'), ('res_id', 'in', (ambient + cold).ids)])
            self.assertEqual(sorted(attachments.mapped('name')), [
                'CoA - INS-01.pdf', 'CoA - PARA-14M.pdf', 'CoA - PARA-8M.pdf', 'CoA - VACX-01.pdf'])

        # 6. Logger file at the pharmacy: 9 °C for an hour, uploaded on the
        #    cold delivery with Cold Chain's "Upload Logger Data".
        #    The readings reach the shipment through the transit hook of
        #    pharmaceutical_base, which Dispatch implements. Cold Chain's own
        #    upload refuses a validated delivery, and deliveries are validated
        #    at dispatch, so the readings are handed to the hook directly.
        with self.subTest('delivery in transit still accepts logger readings'):
            self.assertTrue(cold._pharma_on_the_road())
            self.assertEqual(cold._pharma_transit_loggers(), self.logger)
        start = now - timedelta(hours=1)
        cold.with_user(self.operator)._pharma_record_transit_readings([
            {'read_on': start + timedelta(minutes=offset), 'value': 9.0,
             'logger_id': self.logger.id}
            for offset in range(0, 61, 15)])
        with self.subTest('shipment On Hold, only Insulin affected'):
            self.assertEqual(len(shipment.temperature_ids.filtered(lambda r: r.source == 'logger')), 5)
            self.assertEqual(shipment.state, 'on_hold')
            self.assertEqual(shipment.held_line_ids.product_id, self.insulin)

        # QA rejects the exposed Insulin; the shipment is delivered with POD.
        qa_shipment = shipment.with_user(self.qa_user)
        qa_shipment.excursion_review_note = 'Insulin exposed to 9 °C for 1 h: reject.'
        qa_shipment.action_reject_excursion()
        operator_shipment.write({
            'received_by': 'Pharmacist City Pharmacy',
            'receiver_signature': self.SIGNATURE})
        operator_shipment.action_mark_delivered()
        self.assertEqual(shipment.state, 'delivered')

        # 7. The customer rejects the Insulin: it comes back on a return of
        #    the delivery (proof of delivery itself is the shipment's, read-only).
        return_picking = cold._create_return()
        return_picking.move_ids.filtered(lambda m: m.product_id != self.insulin).unlink()
        return_picking.write({'pharma_return_type': 'damaged',
                              'pharma_return_reason': 'Temperature excursion in transit'})
        delivered = sum(cold.move_ids.filtered(lambda m: m.product_id == self.insulin).mapped('quantity'))
        return_picking.move_ids.product_uom_qty = delivered
        return_picking.action_confirm()
        move = return_picking.move_ids
        move.move_line_ids.unlink()
        env['stock.move.line'].create({
            'move_id': move.id, 'picking_id': return_picking.id,
            'product_id': self.insulin.id, 'uom_id': move.uom_id.id,
            'lot_id': self.insulin_lot.id, 'quantity': delivered,
            'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id})
        move.picked = True
        with self.subTest('the return carries the Insulin only'):
            self.assertEqual(return_picking.move_ids.product_id, self.insulin)
            self.assertEqual(return_picking.location_dest_id, self.returns_quarantine)
        return_picking.button_validate()
        with self.subTest('return lands in returns quarantine'):
            self.assertEqual(return_picking.state, 'done')
            self.assertEqual(Quant._get_available_quantity(
                self.insulin, self.returns_quarantine, self.insulin_lot), 100)
        with self.subTest('QA rejects the returned Insulin: it goes to Disposal'):
            deviation = return_picking.pharma_deviation_id
            self.assertEqual(deviation.stage, 'sales_return')
            qa_dev = deviation.with_user(self.qa_user)
            qa_dev.action_investigate()
            for capa in deviation.capa_ids:
                capa.with_user(self.qa_user).write({'status': 'closed'})
            qa_dev.write({'disposition': 'reject'})
            qa_dev.action_close()
            self.assertEqual(return_picking.pharma_qa_decision, 'dispose')
            self.assertEqual(Quant._get_available_quantity(
                self.insulin, self.returns_quarantine, self.insulin_lot), 0)
            disposal = return_picking.picking_type_id.warehouse_id._get_or_create_dispose_location()
            self.assertEqual(Quant._get_available_quantity(
                self.insulin, disposal, self.insulin_lot), 100)
            self.assertNotEqual(self.insulin_lot.lot_status, 'rejected',
                                'only the returned stock is disposed, not the batch')
        with self.subTest('credit note for the rejected Insulin'):
            refunds = env['account.move'].search([
                ('move_type', '=', 'out_refund'),
                ('partner_id', '=', self.city.partner_id.id)])
            self.assertTrue(refunds, 'no credit note created')
            self.assertEqual(refunds.invoice_line_ids.product_id, self.insulin)
            self.assertEqual(sum(refunds.invoice_line_ids.mapped('quantity')), 100)

        # 8. Complaint received by email (entered by hand) with the product
        # and batch -> New, then QA reviews it.
        complaint = env['pharma.complaint'].create({
            'partner_id': self.city.partner_id.id,
            'product_id': self.paracetamol.id,
            'lot_id': self.para_8m.id,
            'source': 'email',
            'description': 'Paracetamol tablets crumbling: several Paracetamol 500 mg '
                           'strips arrived with broken tablets.',
        })
        with self.subTest('complaint arrives as New – to review'):
            self.assertTrue(complaint)
            self.assertEqual(complaint.state, 'new')
            self.assertEqual(complaint.source, 'email')
            self.assertEqual(complaint.partner_id, self.city.partner_id)
        complaint.with_user(self.qa_user).action_investigate()
        with self.subTest('QA reviews the complaint on the linked batch'):
            self.assertEqual(complaint.state, 'in_review')
            self.assertEqual(complaint.lot_id, self.para_8m)

        # 9. Recall the 14-month Paracetamol batch.
        recall = env['pharma.recall'].with_user(self.qa_user).create({
            'cause': 'other', 'other_cause': 'Quality concern',
            'reason': 'Dissolution failure on stability', 'recall_class': 'class_2',
            'batch_ids': [Command.create({'lot_id': self.para_14m.id})]})
        recall.action_initiate()
        with self.subTest('recalled batch is blocked at once'):
            self.assertEqual(self.para_14m.lot_status, 'recalled')
            new_order = self._order(self.metro, [(self.paracetamol, 100)])
            new_order.action_confirm()
            self.assertNotIn('PARA-14M', self._reserved(new_order.picking_ids, self.paracetamol))
            self.assertNotIn('PARA-APP', self._reserved(new_order.picking_ids, self.paracetamol))
        line = recall.customer_ids.filtered(lambda c: c.partner_id == self.city.partner_id)
        with self.subTest('recall lists City Pharmacy with the delivered quantity'):
            self.assertTrue(line)
            self.assertEqual(line.delivered_qty, 400)

        # City Pharmacy sends the 400 units back.
        recall_return = ambient._create_return()
        recall_return.write({'pharma_return_type': 'other', 'pharma_return_reason': recall.name})
        move = recall_return.move_ids
        move.product_uom_qty = 400
        recall_return.action_confirm()
        move.move_line_ids.unlink()
        env['stock.move.line'].create({
            'move_id': move.id, 'picking_id': recall_return.id,
            'product_id': self.paracetamol.id, 'lot_id': self.para_14m.id, 'quantity': 400,
            'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
            'picked': True})
        recall_return.button_validate()
        with self.subTest('recovered quantity matches delivered quantity'):
            self.assertEqual(recall_return.state, 'done')
            self.assertEqual(line.recovered_qty, line.delivered_qty)
            self.assertEqual(line.unaccounted_qty, 0)
            self.assertTrue(recall.recover_stock)
            self.assertEqual(line.returned_qty, 400)

        # 10. Recovery: the returned goods are moved into the recall location
        # and the deviation decides them (Release: back to stock).
        recall.action_send_notifications()
        recall.customer_ids.filtered(
            lambda c: c.acknowledgement_status == 'pending').action_mark_acknowledged()
        recall.action_start_recovery()
        recall.customer_ids.filtered('unaccounted_qty').unaccounted_explanation = 'Dispensed.'
        recall.action_move_to_recalled_location()
        quants = env['stock.quant']
        recall_loc = recall.location_dest_id
        with self.subTest('returned goods held in the recall location for the QA decision'):
            self.assertEqual(recall.state, 'qa_decision')
            self.assertFalse(line.recovery_picking_id, 'nothing is taken from the customer twice')
            self.assertEqual(quants._get_available_quantity(
                self.paracetamol, recall_loc, lot_id=self.para_14m), 400)
        deviation = recall.deviation_id.with_user(self.qa_user)
        deviation.action_investigate()
        deviation.capa_ids.write({'status': 'closed'})
        deviation.disposition = 'release'
        deviation.action_close()
        with self.subTest('Release closes the recall and puts the batch back in stock'):
            self.assertEqual(recall.state, 'closed')
            self.assertEqual(self.para_14m.lot_status, 'released')
            self.assertEqual(quants._get_available_quantity(
                self.paracetamol, recall_loc, lot_id=self.para_14m), 0)
