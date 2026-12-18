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
from __future__ import annotations

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form

from .common import HospitalTestCommon


class TestHospitalPrescription(HospitalTestCommon):
    """Prescription workflow, line guards, invoicing and visit domains."""

    def test_sequence_and_line_fields(self) -> None:
        rx = self._create_prescription()
        self.assertTrue(rx.name.startswith('RX/'))
        line = rx.line_ids
        self.assertEqual(line.medicine_name, 'HMS Paracetamol 500mg')
        self.assertEqual((line.frequency, line.route), ('once', 'oral'))
        self.assertEqual(line.company_id, rx.company_id)

    def test_confirm_requires_lines(self) -> None:
        rx = self._create_prescription(lines=[])
        with self.assertRaisesRegex(UserError, "at least one medicine"):
            rx.action_confirm()
        self.assertEqual(rx.state, 'draft')

    def test_confirm_and_dispense(self) -> None:
        rx = self._create_prescription()
        rx.action_dispense()
        self.assertEqual(rx.state, 'draft', "only confirmed prescriptions are dispensed")
        self.assertEqual(rx.delivery_count, 0)
        rx.action_confirm()
        self.assertEqual(rx.state, 'confirmed')
        rx.action_dispense()
        self.assertEqual(rx.state, 'dispensed')
        self.assertEqual(rx.delivery_count, 1)
        picking = rx.picking_ids
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.partner_id, rx.patient_id.partner_id)
        self.assertEqual(picking.hospital_prescription_id, rx)
        self.assertEqual(picking.origin, rx.name)
        self.assertEqual(len(picking.move_ids), 1)
        move = picking.move_ids
        self.assertEqual(move.product_id, self.medicine)
        self.assertEqual(move.quantity, 2.0)
        # Verify action_view_deliveries
        action = rx.action_view_deliveries()
        self.assertEqual(action['res_id'], picking.id)
        # Dispensed prescription cannot be cancelled
        rx.action_cancel()
        self.assertEqual(rx.state, 'dispensed', "dispensed prescriptions cannot be cancelled")

    def test_pharmacist_dispenses(self) -> None:
        rx = self._create_prescription(lines=[(self.medicine, 2.0), (self.medicine_2, 1.0)])
        rx.action_confirm()
        rx.with_user(self.user_pharmacist).action_dispense()
        self.assertEqual(rx.state, 'dispensed')
        self.assertEqual(rx.delivery_count, 1)
        picking = rx.picking_ids
        self.assertEqual(picking.state, 'done')
        self.assertEqual(len(picking.move_ids), 2)
        self.assertEqual(
            sorted(picking.move_ids.mapped(lambda m: (m.product_id.name, m.quantity))),
            [('HMS Amoxicillin 250mg', 1.0), ('HMS Paracetamol 500mg', 2.0)],
        )

    def test_cancel_confirmed(self) -> None:
        rx = self._create_prescription()
        rx.action_confirm()
        rx.action_cancel()
        self.assertEqual(rx.state, 'cancelled')

    def test_unlink_guards(self) -> None:
        rx = self._create_prescription()
        rx.action_confirm()
        with self.assertRaisesRegex(UserError, "no longer in draft"):
            rx.line_ids.unlink()
        with self.assertRaisesRegex(UserError, "Cancel it first"):
            rx.unlink()
        rx.action_cancel()
        rx.unlink()
        self.assertFalse(rx.exists())

    def test_draft_line_can_be_removed(self) -> None:
        rx = self._create_prescription(lines=[(self.medicine, 1.0), (self.medicine_2, 3.0)])
        rx.line_ids[0].unlink()
        self.assertEqual(len(rx.line_ids), 1)

    def test_create_invoice_prices_from_product(self) -> None:
        opd = self._create_opd()
        rx = self._create_prescription(
            lines=[(self.medicine, 2.0), (self.medicine_2, 3.0)], opd_id=opd.id,
        )
        rx.action_confirm()
        invoice = self.env['account.move'].browse(rx.action_create_invoice()['res_id'])
        self.assertEqual(invoice.hospital_billing_type, 'pharmacy')
        self.assertEqual(invoice.hospital_prescription_id, rx)
        self.assertEqual(invoice.hospital_opd_id, opd)
        self.assertEqual(
            sorted(invoice.invoice_line_ids.mapped(lambda l: (l.name, l.quantity, l.price_unit))),
            [('HMS Amoxicillin 250mg', 3.0, 40.0), ('HMS Paracetamol 500mg', 2.0, 25.0)],
        )
        self.assertEqual(invoice.amount_untaxed, 2 * 25.0 + 3 * 40.0)
        self.assertEqual(rx.invoice_count, 1)
        self.assertEqual(rx.action_view_invoices()['domain'], [('hospital_prescription_id', '=', rx.id)])

    def test_visit_domains(self) -> None:
        rx = self._create_prescription()
        self.assertIn(['state', '=', 'in_progress'], rx.opd_domain)
        self.assertIn(['patient_id', '=', self.patient.id], rx.opd_domain)
        self.assertIn(['state', '=', 'admitted'], rx.ipd_domain)
        self.assertIn(['doctor_id', '=', self.doctor.id], rx.ipd_domain)

    def test_onchange_patient_clears_visits(self) -> None:
        opd = self._create_opd()
        opd.action_start()
        with Form(self.env['hospital.prescription']) as form:
            form.patient_id = self.patient
            form.doctor_id = self.doctor
            form.opd_id = opd
            form.doctor_id = self.doctor_2
            self.assertFalse(form.opd_id)
            self.assertFalse(form.ipd_id)

    def test_prescription_transition_roles(self) -> None:
        """Nurses cannot confirm, dispense or cancel prescriptions; doctors confirm; pharmacists dispense."""
        rx = self._create_prescription()
        # Nurse cannot confirm, dispense or cancel
        with self.assertRaises(AccessError):
            rx.with_user(self.user_nurse).action_confirm()
        with self.assertRaises(AccessError):
            rx.with_user(self.user_nurse).action_dispense()
        with self.assertRaises(AccessError):
            rx.with_user(self.user_nurse).action_cancel()

        # Pharmacist cannot confirm draft prescription
        with self.assertRaises(AccessError):
            rx.with_user(self.user_pharmacist).action_confirm()

        # Doctor confirms
        rx.with_user(self.user_doctor).action_confirm()
        self.assertEqual(rx.state, 'confirmed')

        # Doctor cannot dispense
        with self.assertRaises(AccessError):
            rx.with_user(self.user_doctor).action_dispense()

        # Pharmacist dispenses
        rx.with_user(self.user_pharmacist).action_dispense()
        self.assertEqual(rx.state, 'dispensed')
        self.assertEqual(rx.delivery_count, 1)

    def test_prescription_doctor_default_and_friendly_error(self) -> None:
        """Doctors auto-default to their own profile, and attempting to select another doctor raises UserError."""
        # 1. default_get auto-populates own doctor
        defaults = self.env['hospital.prescription'].with_user(self.user_doctor).default_get(['doctor_id'])
        self.assertEqual(defaults.get('doctor_id'), self.doctor.id)

        # 2. Creating with another doctor raises friendly UserError
        with self.assertRaisesRegex(UserError, "Doctors can only issue prescriptions under their own profile"):
            self.env['hospital.prescription'].with_user(self.user_doctor).create({
                'patient_id': self.patient.id,
                'doctor_id': self.doctor_2.id,
                'line_ids': [Command.create({'product_id': self.medicine.id, 'quantity': 1.0})],
            })

        # 3. Manager can create for any doctor
        rx_mgr = self.env['hospital.prescription'].with_user(self.user_manager).create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor_2.id,
            'line_ids': [Command.create({'product_id': self.medicine.id, 'quantity': 1.0})],
        })
        self.assertEqual(rx_mgr.doctor_id, self.doctor_2)

        # 4. Doctor cannot reassign to another doctor
        rx_doc = self.env['hospital.prescription'].with_user(self.user_doctor).create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'line_ids': [Command.create({'product_id': self.medicine.id, 'quantity': 1.0})],
        })
        with self.assertRaisesRegex(UserError, "Doctors can only manage prescriptions under their own profile"):
            rx_doc.with_user(self.user_doctor).write({'doctor_id': self.doctor_2.id})
