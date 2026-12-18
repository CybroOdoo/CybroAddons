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

from odoo.exceptions import AccessError, UserError

from .common import HospitalTestCommon


class TestHospitalConsultation(HospitalTestCommon):
    """Consultation window backend: hospital.opd.save_consultation / get_consultation_data."""

    def _payload(self, **vals) -> dict:
        payload = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'chief_complaint': 'Headache',
            'diagnosis': 'Tension headache',
            'temperature': 37.2,
            'pulse_rate': 72,
            'lines': [{
                'product_id': self.medicine.id, 'quantity': 10, 'dosage': '500 mg',
                'frequency': 'twice', 'duration_days': 5, 'route': 'oral',
            }],
            'prescription_notes': 'After food',
        }
        payload.update(vals)
        return payload

    def _save(self, payload, complete=False, user=None):
        Opd = self.env['hospital.opd'].with_user(user or self.user_doctor)
        return Opd.save_consultation(payload, complete=complete)

    def test_new_consultation_creates_visit_and_prescription(self) -> None:
        result = self._save(self._payload())
        opd = self.env['hospital.opd'].browse(result['id'])
        self.assertEqual(opd.state, 'in_progress')
        self.assertEqual((opd.patient_id, opd.doctor_id), (self.patient, self.doctor))
        self.assertEqual((opd.diagnosis, opd.temperature, opd.pulse_rate), ('Tension headache', 37.2, 72))
        prescription = opd.prescription_ids
        self.assertEqual(len(prescription), 1)
        self.assertEqual(result['prescription_id'], prescription.id)
        self.assertEqual((prescription.state, prescription.notes), ('draft', 'After food'))
        line = prescription.line_ids
        self.assertEqual(
            (line.product_id, line.quantity, line.dosage, line.frequency, line.duration_days),
            (self.medicine, 10, '500 mg', 'twice', 5),
        )

    def test_no_medicines_no_prescription(self) -> None:
        result = self._save(self._payload(lines=[], prescription_notes=False))
        self.assertFalse(result['prescription_id'])
        self.assertFalse(self.env['hospital.opd'].browse(result['id']).prescription_ids)

    def test_appointment_is_linked_and_moved_forward(self) -> None:
        appointment = self._create_appointment(chief_complaint='Fever since yesterday')
        appointment.action_confirm()
        result = self._save(self._payload(appointment_id=appointment.id, chief_complaint=False))
        opd = self.env['hospital.opd'].browse(result['id'])
        self.assertEqual(opd.appointment_id, appointment)
        self.assertEqual(appointment.opd_id, opd)
        self.assertEqual(appointment.state, 'in_progress')
        self.assertEqual(opd.chief_complaint, 'Fever since yesterday', "an empty complaint falls back to the appointment's")

    def test_resave_updates_same_visit_and_replaces_lines(self) -> None:
        first = self._save(self._payload())
        second = self._save(self._payload(id=first['id'], diagnosis='Migraine', lines=[{
            'product_id': self.medicine.id, 'quantity': 3, 'frequency': 'sos',
        }]))
        self.assertEqual(second['id'], first['id'])
        self.assertEqual(second['prescription_id'], first['prescription_id'])
        opd = self.env['hospital.opd'].browse(first['id'])
        self.assertEqual(opd.diagnosis, 'Migraine')
        self.assertEqual(opd.prescription_ids.line_ids.mapped('frequency'), ['sos'])

    def test_removing_every_medicine_cancels_empty_draft(self) -> None:
        first = self._save(self._payload())
        second = self._save(self._payload(id=first['id'], lines=[], prescription_notes=False))
        self.assertFalse(second['prescription_id'])
        self.assertEqual(self.env['hospital.prescription'].browse(first['prescription_id']).state, 'cancelled')
        # Adding a medicine again starts a fresh draft rather than reviving the cancelled one.
        third = self._save(self._payload(id=first['id']))
        self.assertNotEqual(third['prescription_id'], first['prescription_id'])
        self.assertEqual(third['prescription_state'], 'draft')

    def test_complete_closes_visit_appointment_and_confirms_prescription(self) -> None:
        appointment = self._create_appointment()
        appointment.action_confirm()
        result = self._save(self._payload(appointment_id=appointment.id), complete=True)
        opd = self.env['hospital.opd'].browse(result['id'])
        self.assertEqual(opd.state, 'done')
        self.assertEqual(appointment.state, 'done')
        self.assertEqual(result['prescription_state'], 'confirmed')

    def test_complete_without_medicines(self) -> None:
        result = self._save(self._payload(lines=[], prescription_notes=False), complete=True)
        self.assertEqual(result['state'], 'done')
        self.assertFalse(result['prescription_id'])

    def test_closed_visit_cannot_be_edited(self) -> None:
        result = self._save(self._payload(), complete=True)
        with self.assertRaises(UserError):
            self._save(self._payload(id=result['id']))

    def test_unknown_payload_keys_are_ignored(self) -> None:
        result = self._save(self._payload(state='done', name='HACKED'))
        opd = self.env['hospital.opd'].browse(result['id'])
        self.assertEqual(opd.state, 'in_progress')
        self.assertNotEqual(opd.name, 'HACKED')

    def test_get_consultation_data_round_trip(self) -> None:
        result = self._save(self._payload())
        opd = self.env['hospital.opd'].browse(result['id']).with_user(self.user_doctor)
        data = opd.get_consultation_data()
        self.assertEqual((data['patient_id'], data['doctor_id']), (self.patient.id, self.doctor.id))
        self.assertEqual(data['values']['diagnosis'], 'Tension headache')
        self.assertEqual(data['prescription_id'], result['prescription_id'])
        self.assertEqual(data['prescription_notes'], 'After food')
        self.assertEqual([line['product_id'] for line in data['lines']], [self.medicine.id])
        self.assertEqual(data['lines'][0]['dosage'], '500 mg')

    def test_doctor_cannot_consult_for_another_doctor(self) -> None:
        with self.assertRaises((AccessError, UserError)):
            self._save(self._payload(doctor_id=self.doctor_2.id))

    def test_open_consultation_action(self) -> None:
        opd = self._create_opd()
        action = opd.action_open_consultation()
        self.assertEqual(action['tag'], 'medico_hospital_management.Consultation')
        self.assertEqual(action['params'], {'opd_id': opd.id})
