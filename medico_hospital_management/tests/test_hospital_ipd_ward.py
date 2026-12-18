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

from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form
from odoo.tools import mute_logger

from .common import HospitalTestCommon


class TestHospitalIpd(HospitalTestCommon):
    """IPD admission lifecycle and its effect on bed occupancy."""

    def test_ipd_sequence_and_defaults(self) -> None:
        ipd = self._create_ipd()
        self.assertTrue(ipd.name.startswith('IPD/'))
        self.assertEqual(ipd.state, 'draft')
        self.assertEqual(self.bed_1.state, 'available', "creating a draft admission does not claim the bed")

    def test_admit_occupies_bed(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        self.assertEqual(ipd.state, 'admitted')
        self.assertEqual(self.bed_1.state, 'occupied')
        self.assertEqual(self.bed_1.patient_id, self.patient)
        self.assertEqual(self.bed_1.ipd_id, ipd)

    def test_admit_into_occupied_bed_fails(self) -> None:
        self._create_ipd().action_admit()
        second = self._create_ipd(patient_id=self.patient_2.id)
        with self.assertRaisesRegex(UserError, "not available"):
            second.action_admit()
        self.assertEqual(second.state, 'draft')

    def test_admit_into_maintenance_bed_fails(self) -> None:
        self.bed_2.action_set_maintenance()
        with self.assertRaises(UserError):
            self._create_ipd(bed=self.bed_2).action_admit()

    def test_discharge_requires_summary(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        with self.assertRaisesRegex(UserError, "discharge summary"):
            ipd.action_discharge()
        self.assertEqual(ipd.state, 'admitted')
        self.assertEqual(self.bed_1.state, 'occupied')

    def test_discharge_releases_bed(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        ipd.discharge_summary = 'Recovered well.'
        ipd.action_discharge()
        self.assertEqual(ipd.state, 'discharged')
        self.assertTrue(ipd.discharge_date)
        self.assertEqual(self.bed_1.state, 'available')
        self.assertFalse(self.bed_1.patient_id)
        self.assertFalse(self.bed_1.ipd_id)

    def test_released_bed_can_be_reused(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        ipd.write({'discharge_summary': 'OK'})
        ipd.action_discharge()
        nxt = self._create_ipd(patient_id=self.patient_2.id)
        nxt.action_admit()
        self.assertEqual(self.bed_1.patient_id, self.patient_2)

    def test_cancel_admitted_releases_bed(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        ipd.action_cancel()
        self.assertEqual(ipd.state, 'cancelled')
        self.assertEqual(self.bed_1.state, 'available')

    def test_cancel_draft_leaves_bed_untouched(self) -> None:
        self.bed_1.action_set_maintenance()
        ipd = self._create_ipd()
        ipd.action_cancel()
        self.assertEqual(ipd.state, 'cancelled')
        self.assertEqual(self.bed_1.state, 'maintenance')

    def test_discharged_admission_cannot_be_cancelled(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        ipd.discharge_summary = 'Done'
        ipd.action_discharge()
        ipd.action_cancel()
        self.assertEqual(ipd.state, 'discharged')

    def test_days_admitted(self) -> None:
        now = fields.Datetime.now()
        ipd = self._create_ipd(admission_date=now - timedelta(days=5, hours=1))
        self.assertEqual(ipd.days_admitted, 5, "running count while still admitted")
        ipd.discharge_date = now - timedelta(days=2)
        self.assertEqual(ipd.days_admitted, 3, "admission-to-discharge span once discharged")

    def test_discharge_before_admission_rejected(self) -> None:
        ipd = self._create_ipd()
        with self.assertRaisesRegex(ValidationError, "before admission"):
            ipd.discharge_date = ipd.admission_date - timedelta(hours=1)

    def test_expected_discharge_onchange_rejects_earlier_date(self) -> None:
        form = Form(self.env['hospital.ipd'])
        form.admission_date = fields.Datetime.now()
        with self.assertRaisesRegex(ValidationError, "Expected discharge"):
            form.expected_discharge = fields.Date.today() - timedelta(days=3)

    def test_unlink_guard(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        with self.assertRaisesRegex(UserError, "medical record"):
            ipd.unlink()
        draft = self._create_ipd(bed=self.bed_2)
        draft.unlink()
        self.assertFalse(draft.exists())

    def test_invoice_and_count(self) -> None:
        ipd = self._create_ipd()
        self.assertEqual(ipd.invoice_count, 0)
        invoice = self.env['account.move'].browse(ipd.action_create_invoice()['res_id'])
        self.assertEqual(invoice.hospital_billing_type, 'ipd')
        self.assertEqual(invoice.hospital_ipd_id, ipd)
        self.assertEqual(ipd.invoice_count, 1)
        action = ipd.action_view_invoices()
        self.assertEqual(action['domain'], [('hospital_ipd_id', '=', ipd.id)])
        self.assertEqual(action['context']['default_hospital_billing_type'], 'ipd')

    def test_ipd_smart_buttons_and_linked_records(self) -> None:
        ipd = self._create_ipd()
        ipd.action_admit()
        self.assertEqual(ipd.prescription_count, 0)
        self.assertEqual(ipd.lab_request_count, 0)

        action_rx = ipd.action_view_prescriptions()
        self.assertEqual(action_rx['domain'], [('ipd_id', '=', ipd.id)])
        self.assertEqual(action_rx['context'].get('default_ipd_id'), ipd.id)
        self.assertEqual(action_rx['context'].get('default_doctor_id'), ipd.doctor_id.id)
        with Form(self.env['hospital.prescription'].with_context(**action_rx['context'])) as form:
            pass
        rx = form.save()
        self.assertEqual(rx.ipd_id, ipd)
        self.assertEqual(rx.patient_id, ipd.patient_id)
        self.assertEqual(rx.doctor_id, ipd.doctor_id)
        self.assertEqual(ipd.prescription_count, 1)

        action_lab = ipd.action_view_lab_requests()
        self.assertEqual(action_lab['domain'], [('ipd_id', '=', ipd.id)])
        self.assertEqual(action_lab['context'].get('default_ipd_id'), ipd.id)
        self.assertEqual(action_lab['context'].get('default_doctor_id'), ipd.doctor_id.id)
        with Form(self.env['hospital.lab.request'].with_context(**action_lab['context'])) as form:
            pass
        lab = form.save()
        self.assertEqual(lab.ipd_id, ipd)
        self.assertEqual(lab.patient_id, ipd.patient_id)
        self.assertEqual(lab.doctor_id, ipd.doctor_id)
        self.assertEqual(ipd.lab_request_count, 1)

    def test_doctor_ipd_creation_under_other_doctor_raises_user_error(self) -> None:
        """When a doctor tries to create an IPD admission under another doctor,
        a clear UserError must be raised instead of an unhandled AccessError."""
        IPDDoctor = self.env['hospital.ipd'].with_user(self.user_doctor)
        with self.assertRaisesRegex(UserError, "Doctors can only create IPD admissions under their own care"):
            IPDDoctor.create({
                'patient_id': self.patient.id,
                'doctor_id': self.doctor_2.id,
                'ward_id': self.ward.id,
                'bed_id': self.bed_1.id,
                'admission_reason': 'Fever',
            })

        # Can create under own profile
        own_ipd = IPDDoctor.create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'ward_id': self.ward.id,
            'bed_id': self.bed_1.id,
            'admission_reason': 'Fever',
        })
        self.assertEqual(own_ipd.doctor_id, self.doctor)

        # Cannot reassign to another doctor
        with self.assertRaisesRegex(UserError, "Doctors can only manage IPD admissions under their own care"):
            own_ipd.write({'doctor_id': self.doctor_2.id})

        # Manager can create and assign any doctor
        mgr_ipd = self.env['hospital.ipd'].with_user(self.user_manager).create({
            'patient_id': self.patient_2.id,
            'doctor_id': self.doctor_2.id,
            'ward_id': self.ward.id,
            'bed_id': self.bed_2.id,
            'admission_reason': 'Checkup',
        })
        self.assertEqual(mgr_ipd.doctor_id, self.doctor_2)

    def test_doctor_ipd_default_doctor(self) -> None:
        """IPD admission defaults to the logged-in doctor."""
        IPDDoctor = self.env['hospital.ipd'].with_user(self.user_doctor)
        ipd = IPDDoctor.create({
            'patient_id': self.patient.id,
            'ward_id': self.ward.id,
            'bed_id': self.bed_1.id,
            'admission_reason': 'Fever',
        })
        self.assertEqual(ipd.doctor_id, self.doctor)


class TestHospitalWardBed(HospitalTestCommon):
    """Ward occupancy statistics and bed status transitions."""

    def test_ward_stats(self) -> None:
        self.assertEqual(self.ward.total_beds, 3)
        self.assertEqual(self.ward.available_beds, 3)
        self.assertEqual(self.ward.occupancy_rate, 0.0)
        self._create_ipd().action_admit()
        self.bed_3.action_set_maintenance()
        self.assertEqual(self.ward.occupied_beds, 1)
        self.assertEqual(self.ward.available_beds, 1)
        self.assertAlmostEqual(self.ward.occupancy_rate, 100.0 / 3, places=2)

    def test_empty_ward_has_zero_rate(self) -> None:
        ward = self.env['hospital.ward'].create({'name': 'Empty HMS Ward'})
        self.assertEqual((ward.total_beds, ward.occupancy_rate), (0, 0.0))

    def test_bed_maintenance_cycle(self) -> None:
        """Verify bed transitions between available and maintenance."""
        self.bed_1.action_set_maintenance()
        self.assertEqual(self.bed_1.state, 'maintenance')
        self.bed_1.action_set_available()
        self.assertEqual(self.bed_1.state, 'available')

    def test_bed_reserved_cycle(self) -> None:
        """Verify bed transitions between available and reserved states."""
        self.bed_1.action_set_reserved()
        self.assertEqual(self.bed_1.state, 'reserved')
        # Check ward stats: reserved bed is neither available nor occupied
        self.assertEqual(self.ward.occupied_beds, 0)
        self.assertEqual(self.ward.available_beds, 2)
        # Releasing reserved bed
        self.bed_1.action_set_available()
        self.assertEqual(self.bed_1.state, 'available')
        self.assertEqual(self.ward.available_beds, 3)

    def test_admit_into_reserved_bed(self) -> None:
        """Verify a patient can be admitted directly into a pre-reserved bed."""
        self.bed_1.action_set_reserved()
        self.assertEqual(self.bed_1.state, 'reserved')
        ipd = self._create_ipd()
        ipd.action_admit()
        self.assertEqual(self.bed_1.state, 'occupied')
        self.assertEqual(self.bed_1.patient_id, self.patient)
        self.assertEqual(self.bed_1.ipd_id, ipd)

    def test_occupied_bed_not_sent_to_maintenance(self) -> None:
        self._create_ipd().action_admit()
        self.bed_1.action_set_maintenance()
        self.bed_1.action_set_available()
        self.assertEqual(self.bed_1.state, 'occupied')

    def test_bed_company_follows_ward(self) -> None:
        self.assertEqual(self.bed_1.company_id, self.ward.company_id)

    def test_bed_name_unique_per_ward(self) -> None:
        other_ward = self.env['hospital.ward'].create({'name': 'HMS Other Ward'})
        bed = self.env['hospital.bed'].create({'name': 'HMS-B1', 'ward_id': other_ward.id})
        self.assertTrue(bed, "same number allowed in another ward")
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            self.env['hospital.bed'].create({'name': 'HMS-B1', 'ward_id': self.ward.id})
            self.env.flush_all()

    def test_occupied_bed_and_ward_cannot_be_deleted(self) -> None:
        self._create_ipd().action_admit()
        with self.assertRaisesRegex(UserError, "occupied"):
            self.bed_1.unlink()
        with self.assertRaisesRegex(UserError, "occupied beds"):
            self.ward.unlink()

    def test_free_ward_deletion_cascades_beds(self) -> None:
        ward = self.env['hospital.ward'].create({'name': 'HMS Temp Ward'})
        bed = self.env['hospital.bed'].create({'name': 'T1', 'ward_id': ward.id})
        ward.unlink()
        self.assertFalse(bed.exists())
