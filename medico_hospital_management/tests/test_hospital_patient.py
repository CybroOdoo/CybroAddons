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


class TestHospitalPatient(TransactionCase):

    def setUp(self) -> None:
        super().setUp()
        # Fresh dict per test: create() fills in partner_id/patient_ref on the
        # vals it receives, which must not leak into the next test.
        self.patient_vals = {
            'name': 'John Doe',
            'gender': 'male',
            'phone': '+1234567890',
        }

    def test_patient_sequence_generated(self) -> None:
        patient = self.env['hospital.patient'].create(self.patient_vals)
        self.assertNotEqual(patient.patient_ref, 'New')
        self.assertTrue(patient.patient_ref.startswith('PAT/'))

    def test_patient_partner_auto_created(self) -> None:
        patient = self.env['hospital.patient'].create(self.patient_vals)
        self.assertTrue(patient.partner_id)
        self.assertEqual(patient.partner_id.name, patient.name)

    def test_patient_age_computed(self) -> None:
        patient = self.env['hospital.patient'].create({
            **self.patient_vals,
            'date_of_birth': '1990-01-01',
        })
        self.assertGreater(patient.age, 0)

    def test_future_date_of_birth_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.env['hospital.patient'].create({
                **self.patient_vals,
                'date_of_birth': '2099-12-31',
            })

    def test_patient_counts_initialized_to_zero(self) -> None:
        patient = self.env['hospital.patient'].create(self.patient_vals)
        self.assertEqual(patient.appointment_count, 0)
        self.assertEqual(patient.opd_count, 0)
        self.assertEqual(patient.ipd_count, 0)


class TestHospitalPatientBehaviour(HospitalTestCommon):
    """Computed fields, deletion guards and smart-button actions."""

    def test_patient_partner_carries_contact_details(self) -> None:
        partner = self.patient.partner_id
        self.assertEqual(partner.name, 'Alice HMS Patient')
        self.assertEqual(partner.email, 'alice.hms@example.com')
        self.assertEqual(partner.phone, '+10000000001')

    def test_patient_existing_partner_is_reused(self) -> None:
        partner = self.env['res.partner'].create({'name': 'Existing Contact'})
        patient = self.env['hospital.patient'].create({
            'name': 'Patient With Partner', 'gender': 'other', 'partner_id': partner.id,
        })
        self.assertEqual(patient.partner_id, partner)

    def test_patient_refs_are_unique(self) -> None:
        p1, p2 = self.env['hospital.patient'].create([
            {'name': 'Seq One', 'gender': 'male'},
            {'name': 'Seq Two', 'gender': 'female'},
        ])
        self.assertNotEqual(p1.patient_ref, p2.patient_ref)

    def test_patient_age_without_birth_date_is_zero(self) -> None:
        self.assertEqual(self.patient_2.age, 0)

    def test_patient_age_on_birthday(self) -> None:
        """Exactly 30 years old today."""
        self.patient_2.date_of_birth = self.today - relativedelta(years=30)
        self.assertEqual(self.patient_2.age, 30)

    def test_patient_age_day_before_birthday(self) -> None:
        """Turns 30 tomorrow, so still 29 today (calendar age, not days // 365)."""
        self.patient_2.date_of_birth = self.today - relativedelta(years=30) + relativedelta(days=1)
        self.assertEqual(self.patient_2.age, 29)

    def test_patient_age_recomputed_when_birth_date_changes(self) -> None:
        self.patient_2.date_of_birth = self.today - relativedelta(years=10, days=10)
        self.assertEqual(self.patient_2.age, 10)
        self.patient_2.date_of_birth = self.today - relativedelta(years=45, days=10)
        self.assertEqual(self.patient_2.age, 45)

    def test_patient_future_birth_date_rejected_on_write(self) -> None:
        with self.assertRaisesRegex(ValidationError, "future"):
            self.patient_2.date_of_birth = self.today + relativedelta(days=1)

    def test_patient_counts_follow_related_records(self) -> None:
        self._create_appointment()
        self._create_appointment()
        self._create_opd()
        self._create_ipd()
        self.assertEqual(self.patient.appointment_count, 2)
        self.assertEqual(self.patient.opd_count, 1)
        self.assertEqual(self.patient.ipd_count, 1)
        self.assertEqual(self.patient_2.appointment_count, 0)

    def test_patient_without_history_can_be_deleted(self) -> None:
        patient = self.env['hospital.patient'].create({'name': 'Disposable', 'gender': 'male'})
        patient.unlink()
        self.assertFalse(patient.exists())

    def test_patient_with_history_cannot_be_deleted(self) -> None:
        cases = {
            'appointments': lambda p: self._create_appointment(patient_id=p.id),
            'OPD visits': lambda p: self._create_opd(patient_id=p.id),
            'IPD admissions': lambda p: self._create_ipd(patient_id=p.id),
            'prescriptions': lambda p: self._create_prescription(patient_id=p.id),
            'lab requests': lambda p: self._create_lab_request(patient_id=p.id),
            'invoices': lambda p: self._create_invoice(hospital_patient_id=p.id),
        }
        for label, make_record in cases.items():
            with self.subTest(label=label):
                patient = self.env['hospital.patient'].create({'name': f'Hist {label}', 'gender': 'male'})
                make_record(patient)
                with self.assertRaisesRegex(UserError, label):
                    patient.unlink()

    def test_patient_archive_hides_from_default_search(self) -> None:
        self.patient_2.active = False
        found = self.env['hospital.patient'].search([('id', '=', self.patient_2.id)])
        self.assertFalse(found)

    def test_patient_view_actions_are_scoped(self) -> None:
        for method, model in (
            ('action_view_appointments', 'hospital.appointment'),
            ('action_view_opd', 'hospital.opd'),
            ('action_view_ipd', 'hospital.ipd'),
        ):
            with self.subTest(method=method):
                action = getattr(self.patient, method)()
                self.assertEqual(action['res_model'], model)
                self.assertEqual(action['domain'], [('patient_id', '=', self.patient.id)])
                self.assertEqual(action['context']['default_patient_id'], self.patient.id)
