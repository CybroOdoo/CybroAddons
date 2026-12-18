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
from odoo.exceptions import AccessError, UserError, ValidationError
from .common import HospitalTestCommon


class TestHospitalPatientReferral(HospitalTestCommon):
    """Inter-department patient referral and transfer test suite."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.neurology_spec = cls.env['hospital.specialization'].create({
            'name': 'HMS Test Neurology',
            'code': 'HMSNEURO',
        })
        cls.neuro_doctor = cls.env['hr.employee'].create({
            'name': 'Dr. Alan Neuro HMS',
            'hospital_role': 'doctor',
            'user_id': cls.user_doctor_2.id,
            'consultation_fee': 750.0,
            'specialization_ids': [Command.link(cls.neurology_spec.id)],
            'qualification': 'MBBS, DM (Neurology)',
        })

    def test_referral_creation_and_defaults(self):
        """Test referral sequence, initial pending status, and patient counts."""
        opd = self._create_opd()
        referral = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'source_opd_id': opd.id,
            'specialization_id': self.neurology_spec.id,
            'priority': '1',
            'reason': 'Persistent severe migraines requiring neurological assessment',
        })
        self.assertTrue(referral.name.startswith('REF/'))
        self.assertEqual(referral.state, 'pending')
        self.assertEqual(referral.department_id, self.env.ref('medico_hospital_management.dept_doctors'))
        self.assertFalse(referral.doctor_id, "Doctor should be optional in referral")
        self.assertIn(referral, self.patient.referral_ids)
        self.assertEqual(self.patient.pending_referral_count, 1)
        self.assertEqual(self.patient.referral_count, 1)
        self.assertIn(referral, opd.referral_ids)
        self.assertEqual(opd.referral_count, 1)

    def test_referral_with_specific_doctor(self):
        """Test referral with an explicitly requested specialist doctor."""
        referral = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'doctor_id': self.neuro_doctor.id,
            'priority': '2',
            'reason': 'Acute stroke signs, emergency neurologist evaluation',
        })
        self.assertEqual(referral.doctor_id, self.neuro_doctor)
        self.assertEqual(referral.priority, '2')

    def test_opd_action_refer_patient(self):
        """Test that OPD consultation provides action to open referral modal."""
        opd = self._create_opd(diagnosis="Suspected complex arrhythmia")
        action = opd.action_refer_patient()
        self.assertEqual(action.get('type'), 'ir.actions.act_window')
        self.assertEqual(action.get('res_model'), 'hospital.patient.referral')
        self.assertEqual(action.get('target'), 'new')
        context = action.get('context', {})
        self.assertEqual(context.get('default_patient_id'), opd.patient_id.id)
        self.assertEqual(context.get('default_referring_doctor_id'), opd.doctor_id.id)
        self.assertEqual(context.get('default_source_opd_id'), opd.id)
        self.assertIn("Suspected complex arrhythmia", context.get('default_reason', ''))

    def test_appointment_booking_links_referral_and_updates_state(self):
        """Test booking an appointment with referral transitions state to 'booked' and then 'completed'."""
        referral = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'reason': 'Neurology consult',
        })
        self.assertEqual(referral.state, 'pending')
        self.assertEqual(self.patient.pending_referral_count, 1)

        # Book appointment using referral as receptionist
        appointment = self.env['hospital.appointment'].with_user(self.user_receptionist).create({
            'patient_id': self.patient.id,
            'doctor_id': self.neuro_doctor.id,
            'appointment_date': self.today,
            'appointment_time': self._next_slot(),
            'appointment_type': 'referral',
            'referral_id': referral.id,
        })
        self.assertEqual(appointment.referral_id, referral)
        self.assertEqual(referral.state, 'booked')
        self.assertEqual(referral.appointment_id, appointment)
        self.assertEqual(self.patient.pending_referral_count, 0)
        self.assertEqual(self.patient.referral_count, 1)

        # Test referring doctor can read the booked appointment of the other doctor
        appt_read = appointment.with_user(self.user_doctor).read(['name', 'doctor_id', 'state'])
        self.assertTrue(appt_read)
        self.assertEqual(appt_read[0]['id'], appointment.id)

        # Check can_manage_appointment and is_assigned_doctor
        appointment.invalidate_recordset(['can_manage_appointment', 'is_assigned_doctor'])
        apt_doctor = appointment.with_user(self.user_doctor)
        self.assertFalse(apt_doctor.can_manage_appointment)
        self.assertFalse(apt_doctor.is_assigned_doctor)

        appointment.invalidate_recordset(['can_manage_appointment', 'is_assigned_doctor'])
        apt_user2 = appointment.with_user(self.user_doctor_2)
        self.assertTrue(apt_user2.can_manage_appointment)
        self.assertTrue(apt_user2.is_assigned_doctor)

        appointment.invalidate_recordset(['can_manage_appointment', 'is_assigned_doctor'])
        self.assertTrue(appointment.with_user(self.user_receptionist).can_manage_appointment)

        # Referring doctor cannot modify other doctor's appointment
        with self.assertRaises(UserError):
            appointment.with_user(self.user_doctor).write({'notes': 'Referring doctor cannot edit'})

        # Move appointment to in_progress then done
        appointment.action_confirm()
        appointment.action_in_progress()
        appointment.action_done()
        self.assertEqual(referral.state, 'completed')

    def test_appointment_cancellation_reverts_referral_to_pending(self):
        """When a booked appointment is cancelled, the referral reverts to pending for re-booking."""
        referral = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'reason': 'Neurology consult',
        })
        appointment = self._create_appointment(
            doctor_id=self.neuro_doctor.id,
            appointment_type='referral',
            referral_id=referral.id,
        )
        self.assertEqual(referral.state, 'booked')

        appointment.action_cancel()
        self.assertEqual(referral.state, 'pending')
        self.assertFalse(referral.appointment_id)
        self.assertEqual(self.patient.pending_referral_count, 1)

    def test_referral_manual_cancel_and_reset(self):
        """Test manually cancelling and resetting a referral."""
        referral = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'reason': 'Initial referral',
        })
        referral.action_cancel()
        self.assertEqual(referral.state, 'cancelled')
        self.assertEqual(self.patient.pending_referral_count, 0)

        referral.action_set_pending()
        self.assertEqual(referral.state, 'pending')
        self.assertEqual(self.patient.pending_referral_count, 1)

    def test_referral_specialization_required_and_access_rights(self):
        """Test specialization is strictly required, clinical access rights, and role restrictions."""
        # Specialization is required
        with self.assertRaises(Exception):
            self.env['hospital.patient.referral'].create({
                'patient_id': self.patient.id,
                'referring_doctor_id': self.doctor.id,
                'specialization_id': False,
                'reason': 'Missing specialization',
            })

        # Doctor can create referral
        referral_doc = self.env['hospital.patient.referral'].with_user(self.user_doctor).create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'reason': 'Created by doctor',
        })
        self.assertTrue(referral_doc.id)

        # Manager can create referral
        referral_mgr = self.env['hospital.patient.referral'].with_user(self.user_manager).create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': self.neurology_spec.id,
            'reason': 'Created by manager',
        })
        self.assertTrue(referral_mgr.id)

        # Receptionist CANNOT create referral (AccessError)
        with self.assertRaises(AccessError):
            self.env['hospital.patient.referral'].with_user(self.user_receptionist).create({
                'patient_id': self.patient.id,
                'referring_doctor_id': self.doctor.id,
                'specialization_id': self.neurology_spec.id,
                'reason': 'Receptionist attempt',
            })

        # Nurse CANNOT create referral (AccessError)
        with self.assertRaises(AccessError):
            self.env['hospital.patient.referral'].with_user(self.user_nurse).create({
                'patient_id': self.patient.id,
                'referring_doctor_id': self.doctor.id,
                'specialization_id': self.neurology_spec.id,
                'reason': 'Nurse attempt',
            })

        # Receptionist and Nurse CAN read referral
        self.assertTrue(referral_doc.with_user(self.user_receptionist).read(['name', 'specialization_id']))
        self.assertTrue(referral_doc.with_user(self.user_nurse).read(['name', 'specialization_id']))

        # Receptionist and Nurse CANNOT edit referral (AccessError)
        with self.assertRaises(AccessError):
            referral_doc.with_user(self.user_receptionist).write({'reason': 'Receptionist edit attempt'})
        with self.assertRaises(AccessError):
            referral_doc.with_user(self.user_nurse).write({'reason': 'Nurse edit attempt'})

        # Doctor cannot modify another doctor's referral (UserError)
        with self.assertRaises(UserError):
            referral_doc.with_user(self.user_doctor_2).write({'reason': 'Other doctor edit attempt'})

        # Referring doctor cannot be altered once created
        with self.assertRaises(UserError):
            referral_doc.with_user(self.user_doctor).write({'referring_doctor_id': self.neuro_doctor.id})

        # Doctor cannot create referral on behalf of another doctor
        with self.assertRaises(UserError) as cm:
            self.env['hospital.patient.referral'].with_user(self.user_doctor).create({
                'patient_id': self.patient.id,
                'referring_doctor_id': self.neuro_doctor.id,
                'specialization_id': self.neurology_spec.id,
                'reason': 'Trying to create for another doctor',
            })
        self.assertIn("You can only author referrals on behalf of yourself", str(cm.exception))

        # Doctor CAN edit their own pending referral notes
        referral_doc.with_user(self.user_doctor).write({'reason': 'Updated clinical notes by doctor'})
        self.assertEqual(referral_doc.reason, 'Updated clinical notes by doctor')

    def test_referral_doctor_filtering_onchange_and_constrains(self):
        """Test dynamic doctor filtering by specialization in referral and constraint validation."""
        cardio_spec = self.env['hospital.specialization'].create({
            'name': 'HMS Test Cardiology Spec',
            'code': 'HMSCARDIO',
        })
        cardio_doctor = self.env['hr.employee'].create({
            'name': 'Dr. Cardio HMS',
            'hospital_role': 'doctor',
            'user_id': self.user_doctor.id,
            'specialization_ids': [Command.link(cardio_spec.id)],
        })

        # Test onchange specialization filters doctor domain
        referral = self.env['hospital.patient.referral'].new({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': cardio_spec.id,
            'doctor_id': self.neuro_doctor.id,  # Neuro doctor selected initially
        })
        res = referral._onchange_specialization_id()
        # Doctor should be cleared because neuro_doctor does not have cardio_spec
        self.assertFalse(referral.doctor_id)
        # Domain should restrict doctor_id to cardio_spec
        self.assertIn(('specialization_ids', 'in', [cardio_spec.id]), res['domain']['doctor_id'])

        # Test selecting doctor auto-syncs specialization and department
        referral.doctor_id = cardio_doctor
        referral._onchange_doctor_id()
        self.assertEqual(referral.specialization_id, cardio_spec)
        self.assertEqual(referral.department_id, cardio_doctor.department_id or self.env.ref('medico_hospital_management.dept_doctors'))

        # Test constraint blocks mismatched doctor and specialization
        with self.assertRaises(ValidationError):
            self.env['hospital.patient.referral'].create({
                'patient_id': self.patient.id,
                'referring_doctor_id': self.doctor.id,
                'specialization_id': cardio_spec.id,
                'doctor_id': self.neuro_doctor.id,  # Mismatched!
                'reason': 'Testing constraint validation',
            })
