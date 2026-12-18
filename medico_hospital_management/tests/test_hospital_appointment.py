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

from dateutil.relativedelta import relativedelta

from odoo.tests.common import TransactionCase
from odoo.exceptions import UserError, ValidationError

from .common import HospitalTestCommon


class TestHospitalAppointment(TransactionCase):

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.patient = cls.env['hospital.patient'].create({
            'name': 'Test Patient',
            'gender': 'female',
            'phone': '+9876543210',
        })
        cls.specialization = cls.env['hospital.specialization'].create({
            'name': 'General Medicine',
        })
        cls.doctor = cls.env['hr.employee'].create({
            'name': 'Dr. Test',
            'hospital_role': 'doctor',
            'specialization_ids': [(4, cls.specialization.id)],
        })

    def _create_appointment(self) -> object:
        from odoo import fields
        return self.env['hospital.appointment'].create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'appointment_date': fields.Date.context_today(self.env['hospital.appointment']),
            'appointment_time': 10.0,
        })

    def test_appointment_sequence_generated(self) -> None:
        appt = self._create_appointment()
        self.assertNotEqual(appt.name, 'New')
        self.assertTrue(appt.name.startswith('APT/'))

    def test_appointment_initial_state_draft(self) -> None:
        appt = self._create_appointment()
        self.assertEqual(appt.state, 'draft')

    def test_appointment_confirm_flow(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        self.assertEqual(appt.state, 'confirmed')

    def test_appointment_cancel(self) -> None:
        appt = self._create_appointment()
        appt.action_cancel()
        self.assertEqual(appt.state, 'cancelled')

    def test_appointment_creates_opd(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_create_opd()
        self.assertTrue(appt.opd_id)
        self.assertEqual(appt.opd_id.patient_id, self.patient)
        self.assertEqual(appt.opd_id.doctor_id, self.doctor)

    def test_appointment_conflict_raises_validation_error(self) -> None:
        self._create_appointment()
        with self.assertRaisesRegex(ValidationError, "This patient already has an appointment for the selected time slot."):
            self._create_appointment()


    def test_appointment_update_self_no_conflict(self) -> None:
        appt = self._create_appointment()
        appt.write({'notes': 'Updating existing appointment notes'})
        self.assertEqual(appt.notes, 'Updating existing appointment notes')

    def test_appointment_different_time_or_date_allowed(self) -> None:
        self._create_appointment()
        from odoo import fields
        appt2 = self.env['hospital.appointment'].create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'appointment_date': fields.Date.context_today(self.env['hospital.appointment']),
            'appointment_time': 11.5,
        })
        self.assertTrue(appt2.id)

    def test_appointment_cancelled_allows_new_booking(self) -> None:
        appt1 = self._create_appointment()
        appt1.action_cancel()
        appt2 = self._create_appointment()
        self.assertTrue(appt2.id)

    def test_appointment_different_patient_same_time_allowed(self) -> None:
        self._create_appointment()
        patient2 = self.env['hospital.patient'].create({
            'name': 'Second Patient',
            'gender': 'male',
        })
        from odoo import fields
        appt2 = self.env['hospital.appointment'].create({
            'patient_id': patient2.id,
            'doctor_id': self.doctor.id,
            'appointment_date': fields.Date.context_today(self.env['hospital.appointment']),
            'appointment_time': 10.0,
        })
        self.assertTrue(appt2.id)


class TestHospitalAppointmentWorkflow(HospitalTestCommon):
    """Full state machine, date rules, deletion guards and generated records."""

    def test_full_workflow_through_opd(self) -> None:
        appt = self._create_appointment(chief_complaint='Chest pain')
        appt.action_confirm()
        action = appt.action_create_opd()
        self.assertEqual(appt.state, 'in_progress')
        opd = appt.opd_id
        self.assertEqual(action['res_model'], 'hospital.opd')
        self.assertEqual(action['res_id'], opd.id)
        self.assertEqual(opd.appointment_id, appt)
        self.assertEqual(opd.chief_complaint, 'Chest pain')
        self.assertEqual(opd.date, appt.appointment_date)
        opd.action_start()
        opd.action_done()
        self.assertEqual(opd.state, 'done')
        self.assertEqual(appt.state, 'done', "Completing the OPD visit completes its appointment")

    def test_transitions_ignore_wrong_source_state(self) -> None:
        appt = self._create_appointment()
        appt.action_in_progress()
        self.assertEqual(appt.state, 'draft', "draft cannot jump to in_progress")
        appt.action_done()
        self.assertEqual(appt.state, 'draft', "draft cannot jump to done")
        appt.action_confirm()
        appt.action_in_progress()
        appt.action_done()
        self.assertEqual(appt.state, 'done')
        appt.action_cancel()
        self.assertEqual(appt.state, 'done', "done appointments cannot be cancelled")

    def test_past_date_rejected_for_draft(self) -> None:
        with self.assertRaisesRegex(ValidationError, "past"):
            self._create_appointment(appointment_date=self.today - relativedelta(days=1))

    def test_past_date_allowed_once_confirmed(self) -> None:
        appt = self._create_appointment(appointment_date=self.today - relativedelta(days=2), state='confirmed')
        self.assertEqual(appt.state, 'confirmed')

    def test_future_date_allowed(self) -> None:
        appt = self._create_appointment(appointment_date=self.today + relativedelta(days=7))
        self.assertEqual(appt.state, 'draft')

    def test_rescheduling_into_taken_slot_rejected(self) -> None:
        appt1 = self._create_appointment()
        appt2 = self._create_appointment()
        with self.assertRaises(ValidationError):
            appt2.appointment_time = appt1.appointment_time

    def test_unlink_allowed_for_draft_and_cancelled(self) -> None:
        draft = self._create_appointment()
        cancelled = self._create_appointment()
        cancelled.action_cancel()
        (draft | cancelled).unlink()
        self.assertFalse((draft | cancelled).exists())

    def test_unlink_blocked_in_progress_and_done(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_in_progress()
        with self.assertRaisesRegex(UserError, "Cancel it first"):
            appt.unlink()
        appt.action_done()
        with self.assertRaisesRegex(UserError, "Cancel it first"):
            appt.unlink()

    def test_create_invoice_uses_consultation_fee(self) -> None:
        appt = self._create_appointment()
        appt.action_confirm()
        appt.action_create_opd()
        action = appt.action_create_invoice()
        invoice = self.env['account.move'].browse(action['res_id'])
        self.assertEqual(invoice.hospital_appointment_id, appt)
        self.assertEqual(invoice.hospital_opd_id, appt.opd_id)
        self.assertEqual(invoice.hospital_billing_type, 'opd')
        self.assertEqual(invoice.hospital_patient_id, self.patient)
        self.assertEqual(len(invoice.invoice_line_ids), 1)
        self.assertIn(self.doctor.name, invoice.invoice_line_ids.name)
        self.assertEqual(invoice.amount_untaxed, 500.0)
        self.assertEqual(appt.invoice_count, 1)
        view = appt.action_view_invoices()
        self.assertEqual(view['domain'], [('hospital_appointment_id', '=', appt.id)])

    def test_related_patient_fields(self) -> None:
        appt = self._create_appointment()
        self.assertEqual(appt.patient_gender, 'female')
        self.assertEqual(appt.patient_age, self.patient.age)
