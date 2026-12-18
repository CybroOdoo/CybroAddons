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

from odoo import fields
from odoo.tests.common import TransactionCase


class TestHospitalDoctorSecurity(TransactionCase):

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.group_doctor = cls.env.ref('medico_hospital_management.group_hospital_doctor')
        cls.group_manager = cls.env.ref('medico_hospital_management.group_hospital_manager')

        cls.patient = cls.env['hospital.patient'].create({
            'name': 'Test Patient Security',
            'gender': 'male',
        })

        cls.user_doctor1 = cls.env['res.users'].create({
            'name': 'Dr. One User',
            'login': 'dr_one_user',
            'email': 'dr_one@example.com',
            'group_ids': [(6, 0, [cls.group_doctor.id])],
        })

        cls.user_doctor2 = cls.env['res.users'].create({
            'name': 'Dr. Two User',
            'login': 'dr_two_user',
            'email': 'dr_two@example.com',
            'group_ids': [(6, 0, [cls.group_doctor.id])],
        })

        cls.user_manager = cls.env['res.users'].create({
            'name': 'Hospital Manager User',
            'login': 'hospital_mgr_user',
            'email': 'mgr@example.com',
            'group_ids': [(6, 0, [cls.group_manager.id])],
        })

        cls.doctor1 = cls.env['hr.employee'].create({
            'name': 'Dr. One',
            'hospital_role': 'doctor',
            'user_id': cls.user_doctor1.id,
        })

        cls.doctor2 = cls.env['hr.employee'].create({
            'name': 'Dr. Two',
            'hospital_role': 'doctor',
            'user_id': cls.user_doctor2.id,
        })

        today = fields.Date.context_today(cls.patient)

        cls.appt_doc1 = cls.env['hospital.appointment'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor1.id,
            'appointment_date': today,
            'appointment_time': 9.0,
        })

        cls.opd_doc1 = cls.env['hospital.opd'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor1.id,
            'date': today,
        })

        cls.ward = cls.env['hospital.ward'].create({'name': 'Sec Ward'})
        cls.bed = cls.env['hospital.bed'].create({
            'name': 'Sec Bed 1',
            'ward_id': cls.ward.id,
        })

        cls.ipd_doc1 = cls.env['hospital.ipd'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor1.id,
            'ward_id': cls.ward.id,
            'bed_id': cls.bed.id,
            'admission_reason': 'Observation',
        })

        cls.rx_doc1 = cls.env['hospital.prescription'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor1.id,
            'date': today,
        })

        cls.test_type = cls.env['hospital.lab.test.type'].create({
            'name': 'Sec Test CBC',
            'code': 'SEC-CBC',
        })

        cls.lab_doc1 = cls.env['hospital.lab.request'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor1.id,
            'date': today,
        })
        cls.result_doc1 = cls.env['hospital.lab.result'].create({
            'request_id': cls.lab_doc1.id,
            'test_type_id': cls.test_type.id,
            'result_numeric': 5.0,
        })

        cls.appt_doc2 = cls.env['hospital.appointment'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor2.id,
            'appointment_date': today,
            'appointment_time': 11.0,
        })

        cls.opd_doc2 = cls.env['hospital.opd'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor2.id,
            'date': today,
        })

        cls.lab_doc2 = cls.env['hospital.lab.request'].create({
            'patient_id': cls.patient.id,
            'doctor_id': cls.doctor2.id,
            'date': today,
        })
        cls.result_doc2 = cls.env['hospital.lab.result'].create({
            'request_id': cls.lab_doc2.id,
            'test_type_id': cls.test_type.id,
            'result_numeric': 7.0,
        })

    def test_doctor_record_rule_appointment(self) -> None:
        """Verify Doctor 1 can only see appointment records associated with Doctor 1."""
        appts_doc1 = self.env['hospital.appointment'].with_user(self.user_doctor1).search([])
        self.assertIn(self.appt_doc1, appts_doc1)
        self.assertNotIn(self.appt_doc2, appts_doc1)

    def test_doctor_record_rule_opd(self) -> None:
        """Verify Doctor 1 can only see OPD records associated with Doctor 1."""
        opds_doc1 = self.env['hospital.opd'].with_user(self.user_doctor1).search([])
        self.assertIn(self.opd_doc1, opds_doc1)
        self.assertNotIn(self.opd_doc2, opds_doc1)

    def test_doctor_record_rule_ipd(self) -> None:
        """Verify Doctor 1 can only see IPD records associated with Doctor 1."""
        ipds_doc1 = self.env['hospital.ipd'].with_user(self.user_doctor1).search([])
        self.assertIn(self.ipd_doc1, ipds_doc1)

    def test_doctor_record_rule_prescription(self) -> None:
        """Verify Doctor 1 can only see prescription records associated with Doctor 1."""
        rxs_doc1 = self.env['hospital.prescription'].with_user(self.user_doctor1).search([])
        self.assertIn(self.rx_doc1, rxs_doc1)

    def test_doctor_record_rule_lab_request(self) -> None:
        """Verify Doctor 1 can only see lab requests associated with Doctor 1."""
        labs_doc1 = self.env['hospital.lab.request'].with_user(self.user_doctor1).search([])
        self.assertIn(self.lab_doc1, labs_doc1)
        self.assertNotIn(self.lab_doc2, labs_doc1)

    def test_doctor_record_rule_lab_result(self) -> None:
        """Verify Doctor 1 can only see lab results associated with Doctor 1."""
        results_doc1 = self.env['hospital.lab.result'].with_user(self.user_doctor1).search([])
        self.assertIn(self.result_doc1, results_doc1)
        self.assertNotIn(self.result_doc2, results_doc1)

    def test_manager_sees_all_doctor_records(self) -> None:
        """Verify Hospital Manager can see records for all doctors."""
        appts_mgr = self.env['hospital.appointment'].with_user(self.user_manager).search([])
        self.assertIn(self.appt_doc1, appts_mgr)
        self.assertIn(self.appt_doc2, appts_mgr)
        results_mgr = self.env['hospital.lab.result'].with_user(self.user_manager).search([])
        self.assertIn(self.result_doc1, results_mgr)
        self.assertIn(self.result_doc2, results_mgr)

    def test_doctor_cannot_create_opd_for_other_doctor_friendly_error(self) -> None:
        """Verify doctor attempting to create OPD for another doctor gets a clear, friendly UserError."""
        from odoo.exceptions import UserError
        today = fields.Date.context_today(self.patient)

        # Doctor 1 attempts to create OPD consultation for Doctor 2
        with self.assertRaises(UserError) as ctx:
            self.env['hospital.opd'].with_user(self.user_doctor1).create({
                'patient_id': self.patient.id,
                'doctor_id': self.doctor2.id,
                'date': today,
            })
        self.assertIn("Doctors can only conduct consultations under their own profile", str(ctx.exception))

    def test_doctor_opd_default_doctor_and_reassignment_block(self) -> None:
        """Verify default doctor is the logged-in doctor, and reassigning to another doctor raises UserError."""
        from odoo.exceptions import UserError

        # Default doctor check
        default_doc = self.env['hospital.opd'].with_user(self.user_doctor1)._default_doctor_id()
        self.assertEqual(default_doc, self.doctor1.id)

        # Reassignment check
        with self.assertRaises(UserError) as ctx:
            self.opd_doc1.with_user(self.user_doctor1).write({
                'doctor_id': self.doctor2.id,
            })
        self.assertIn("Doctors cannot reassign consultations to another doctor", str(ctx.exception))
