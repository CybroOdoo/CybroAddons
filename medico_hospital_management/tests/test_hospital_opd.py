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

from odoo.exceptions import UserError
from odoo.tests import Form

from .common import HospitalTestCommon


class TestHospitalOpd(HospitalTestCommon):
    """OPD consultation: sequence, BMI, state machine, generated records, onchange."""

    def test_opd_sequence_and_defaults(self) -> None:
        opd = self._create_opd()
        self.assertTrue(opd.name.startswith('OPD/'))
        self.assertEqual(opd.state, 'draft')
        self.assertEqual(opd.company_id, self.company)

    def test_bmi_computed_from_cm(self) -> None:
        opd = self._create_opd(weight=70.0, height=175.0)
        self.assertAlmostEqual(opd.bmi, 22.86, places=2)

    def test_bmi_zero_when_missing_measure(self) -> None:
        self.assertEqual(self._create_opd(weight=70.0).bmi, 0.0)
        self.assertEqual(self._create_opd(height=170.0).bmi, 0.0)

    def test_state_machine(self) -> None:
        opd = self._create_opd()
        opd.action_done()
        self.assertEqual(opd.state, 'draft', "a draft visit cannot be completed directly")
        opd.action_start()
        self.assertEqual(opd.state, 'in_progress')
        opd.action_done()
        self.assertEqual(opd.state, 'done')
        opd.action_cancel()
        self.assertEqual(opd.state, 'done', "a completed visit cannot be cancelled")

    def test_cancel_from_draft_and_in_progress(self) -> None:
        draft, started = self._create_opd(), self._create_opd()
        started.action_start()
        (draft | started).action_cancel()
        self.assertEqual(set((draft | started).mapped('state')), {'cancelled'})

    def test_done_without_appointment(self) -> None:
        opd = self._create_opd()
        opd.action_start()
        self.assertTrue(opd.action_done())
        self.assertEqual(opd.state, 'done')

    def test_unlink_guard(self) -> None:
        opd = self._create_opd()
        opd.action_start()
        with self.assertRaisesRegex(UserError, "Cancel it first"):
            opd.unlink()
        opd.action_cancel()
        opd.unlink()
        self.assertFalse(opd.exists())

    def test_create_prescription_from_opd(self) -> None:
        opd = self._create_opd()
        action = opd.action_create_prescription()
        rx = self.env['hospital.prescription'].browse(action['res_id'])
        self.assertEqual(rx.opd_id, opd)
        self.assertEqual(rx.patient_id, self.patient)
        self.assertEqual(rx.doctor_id, self.doctor)
        self.assertEqual(rx.date, opd.date)
        self.assertEqual(opd.prescription_count, 1)
        self.assertEqual(opd.action_view_prescriptions()['domain'], [('opd_id', '=', opd.id)])

    def test_create_invoice_from_opd(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_create_opd()
        opd = appt.opd_id
        invoice = self.env['account.move'].browse(opd.action_create_invoice()['res_id'])
        self.assertEqual(invoice.hospital_opd_id, opd)
        self.assertEqual(invoice.hospital_appointment_id, appt)
        self.assertEqual(invoice.amount_untaxed, self.doctor.consultation_fee)
        self.assertEqual(opd.invoice_count, 1)
        self.assertEqual(opd.action_view_invoices()['domain'], [('hospital_opd_id', '=', opd.id)])

    def test_lab_request_count(self) -> None:
        opd = self._create_opd()
        self._create_lab_request(opd_id=opd.id)
        self._create_lab_request(opd_id=opd.id)
        self.assertEqual(opd.lab_request_count, 2)
        self.assertEqual(opd.action_view_lab_requests()['domain'], [('opd_id', '=', opd.id)])

    def test_appointment_domain(self) -> None:
        opd = self._create_opd()
        self.assertEqual(opd.appointment_domain, [
            ['patient_id', '=', self.patient.id],
            ['doctor_id', '=', self.doctor.id],
            ['state', '=', 'confirmed'],
        ])

    def test_onchange_patient_clears_appointment(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        with Form(self.env['hospital.opd']) as form:
            form.patient_id = self.patient
            form.doctor_id = self.doctor
            form.appointment_id = appt
            form.patient_id = self.patient_2
            self.assertFalse(form.appointment_id)

    def test_smart_button_creates_linked_records(self) -> None:
        opd = self._create_opd()
        opd.action_start()

        action_rx = opd.action_view_prescriptions()
        self.assertEqual(action_rx['context'].get('default_opd_id'), opd.id)
        self.assertEqual(action_rx['context'].get('default_doctor_id'), opd.doctor_id.id)
        with Form(self.env['hospital.prescription'].with_context(**action_rx['context'])) as form:
            pass
        rx = form.save()
        self.assertEqual(rx.opd_id, opd)
        self.assertEqual(rx.patient_id, opd.patient_id)
        self.assertEqual(rx.doctor_id, opd.doctor_id)

        action_lab = opd.action_view_lab_requests()
        self.assertEqual(action_lab['context'].get('default_opd_id'), opd.id)
        self.assertEqual(action_lab['context'].get('default_doctor_id'), opd.doctor_id.id)
        with Form(self.env['hospital.lab.request'].with_context(**action_lab['context'])) as form:
            pass
        lab = form.save()
        self.assertEqual(lab.opd_id, opd)
        self.assertEqual(lab.patient_id, opd.patient_id)
        self.assertEqual(lab.doctor_id, opd.doctor_id)
