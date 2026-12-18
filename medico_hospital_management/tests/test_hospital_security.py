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
from odoo.tests import new_test_user

from .common import HospitalTestCommon

ROLES = ('receptionist', 'nurse', 'doctor', 'lab_tech', 'pharmacist', 'billing', 'manager')

# Expected model access per role as "RWCU" (read, write, create, unlink),
# mirroring security/ir.access.csv. '-' means no access at all.
ACCESS_MATRIX = {
    'hospital.patient': ('RWC-', 'RW--', 'RW--', 'R---', 'R---', 'R---', 'RWCU'),
    'hr.employee': ('R---', 'R---', 'RW--', 'R---', 'R---', 'R---', 'RWCU'),
    'hospital.specialization': ('R---', '----', 'R---', 'R---', '----', '----', 'RWCU'),
    'hospital.appointment': ('RWC-', 'RW--', 'RW--', 'R---', 'R---', 'R---', 'RWCU'),
    'hospital.ward': ('R---', 'R---', 'R---', '----', '----', 'R---', 'RWCU'),
    'hospital.bed': ('----', 'RW--', 'RW--', '----', '----', '----', 'RWCU'),
    'hospital.opd': ('R---', 'RW--', 'RWC-', 'R---', 'R---', 'R---', 'RWCU'),
    'hospital.ipd': ('R---', 'RW--', 'RWC-', 'R---', 'R---', 'R---', 'RWCU'),
    'hospital.prescription': ('----', 'R---', 'RWC-', '----', 'RW--', '----', 'RWCU'),
    'hospital.prescription.line': ('----', 'R---', 'RWCU', '----', 'RW--', '----', 'RWCU'),
    'hospital.lab.test.type': ('----', 'R---', 'R---', 'R---', '----', '----', 'RWCU'),
    'hospital.lab.request': ('----', 'R---', 'RWC-', 'RW--', '----', '----', 'RWCU'),
    'hospital.lab.result': ('----', 'R---', 'R---', 'RWC-', '----', '----', 'RWCU'),
    'hospital.insurance.company': ('----', '----', '----', '----', '----', 'R---', 'RWCU'),
    # Hospital services are billed as customer invoices: only billing
    # officers (and managers, who imply them) get Invoicing rights.
    'account.move': ('----', '----', '----', '----', '----', 'RWCU', 'RWCU'),
    'hospital.online.consultation': ('----', 'RW--', 'RWC-', 'R---', 'R---', 'R---', 'RWCU'),
    'hospital.patient.referral': ('R---', 'R---', 'RWC-', 'R---', 'R---', 'R---', 'RWCU'),
}
OPERATIONS = (('R', 'read'), ('W', 'write'), ('C', 'create'), ('U', 'unlink'))


class TestHospitalAccessRights(HospitalTestCommon):
    """Model-level access (ir.access.csv) for every hospital role."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.role_users = dict(zip(ROLES, (
            cls.user_receptionist, cls.user_nurse, cls.user_doctor, cls.user_lab_tech,
            cls.user_pharmacist, cls.user_billing, cls.user_manager,
        )))

    def test_access_matrix(self) -> None:
        for model, per_role in ACCESS_MATRIX.items():
            for role, expected in zip(ROLES, per_role):
                Model = self.env[model].with_user(self.role_users[role])
                for flag, operation in OPERATIONS:
                    with self.subTest(model=model, role=role, operation=operation):
                        allowed = flag in expected
                        self.assertEqual(Model.has_access(operation), allowed)
                        if not allowed:
                            with self.assertRaises(AccessError):
                                Model.check_access(operation)

    def test_settings_admin_may_run_reports(self) -> None:
        self.env['hospital.report'].with_user(self.user_system)._check_report_access()

    # --- concrete operations ------------------------------------------- #

    def test_receptionist_registers_patient_and_books(self) -> None:
        env = self.env(user=self.user_receptionist)
        patient = env['hospital.patient'].create({'name': 'Walk-in', 'gender': 'male'})
        appt = env['hospital.appointment'].create({
            'patient_id': patient.id, 'doctor_id': self.doctor.id,
            'appointment_date': self.today, 'appointment_time': 15.0,
        })
        appt.action_confirm()
        self.assertEqual(appt.state, 'confirmed')
        with self.assertRaises(AccessError):
            patient.unlink()
        with self.assertRaises(AccessError):
            env['hospital.prescription'].search([('id', '=', 0)])
        with self.assertRaises(AccessError):
            env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': patient.partner_id.id,
                'hospital_patient_id': patient.id, 'hospital_billing_type': 'opd',
            })

    def test_nurse_updates_vitals_but_cannot_create_records(self) -> None:
        opd = self._create_opd()
        opd.with_user(self.user_nurse).write({'temperature': 37.8, 'pulse_rate': 90})
        self.assertEqual(opd.temperature, 37.8)
        with self.assertRaises(AccessError):
            self.env['hospital.patient'].with_user(self.user_nurse).create({'name': 'X', 'gender': 'male'})
        with self.assertRaises(AccessError):
            self.env['hospital.opd'].with_user(self.user_nurse).create({
                'patient_id': self.patient.id, 'doctor_id': self.doctor.id,
            })
        with self.assertRaises(AccessError):
            self._create_prescription().with_user(self.user_nurse).write({'notes': 'x'})

    def test_lab_tech_cannot_touch_patients_or_requests_creation(self) -> None:
        with self.assertRaises(AccessError):
            self.patient.with_user(self.user_lab_tech).write({'note': 'x'})
        with self.assertRaises(AccessError):
            self.env['hospital.lab.request'].with_user(self.user_lab_tech).create({
                'patient_id': self.patient.id, 'doctor_id': self.doctor.id,
            })
        request = self._create_lab_request()
        request.action_collect_sample()
        with self.assertRaises(AccessError):
            request.test_ids.with_user(self.user_lab_tech).unlink()

    def test_doctor_cannot_collect_sample_or_process_lab(self) -> None:
        """Ensure doctors cannot collect samples or process lab requests."""
        request = self._create_lab_request()
        request.action_request()
        with self.assertRaises(UserError):
            request.with_user(self.user_doctor).action_collect_sample()
        with self.assertRaises(UserError):
            request.with_user(self.user_doctor).action_start_processing()
        with self.assertRaises(UserError):
            request.with_user(self.user_doctor).action_done()

    def test_archiving_permissions(self) -> None:
        """Verify only managers can archive catalog records and archived filter works."""
        test_type = self.test_cbc
        # Doctor cannot archive lab test type
        with self.assertRaises((UserError, AccessError)):
            test_type.with_user(self.user_doctor).action_archive()

        # Manager can archive and unarchive lab test type
        test_type.with_user(self.user_manager).action_archive()
        self.assertFalse(test_type.active)
        archived_types = self.env['hospital.lab.test.type'].with_context(active_test=False).search([('active', '=', False)])
        self.assertIn(test_type, archived_types)
        test_type.with_user(self.user_manager).action_unarchive()
        self.assertTrue(test_type.active)

        # Doctor cannot archive ward
        with self.assertRaises((UserError, AccessError)):
            self.ward.with_user(self.user_doctor).action_archive()

        # Manager can archive ward
        self.ward.with_user(self.user_manager).action_archive()
        self.assertFalse(self.ward.active)
        self.ward.with_user(self.user_manager).action_unarchive()
        self.assertTrue(self.ward.active)

        # Doctor cannot archive patient
        with self.assertRaises((UserError, AccessError)):
            self.patient.with_user(self.user_doctor).action_archive()

        # Manager can archive patient
        self.patient.with_user(self.user_manager).action_archive()
        self.assertFalse(self.patient.active)
        self.patient.with_user(self.user_manager).action_unarchive()
        self.assertTrue(self.patient.active)


    def test_pharmacist_cannot_prescribe(self) -> None:
        with self.assertRaises(AccessError):
            self.env['hospital.prescription'].with_user(self.user_pharmacist).create({
                'patient_id': self.patient.id, 'doctor_id': self.doctor.id,
            })
        with self.assertRaises(AccessError):
            self._create_lab_request().with_user(self.user_pharmacist).read(['name'])

    def test_billing_officer_limits(self) -> None:
        invoice = self._create_invoice().with_user(self.user_billing)
        invoice.write({'hospital_insurance_policy_no': 'POL-1'})
        self.assertEqual(invoice.hospital_insurance_policy_no, 'POL-1')
        with self.assertRaises(AccessError):
            self.insurer.with_user(self.user_billing).write({'coverage_percentage': 10.0})
        with self.assertRaises(AccessError):
            self.env['hospital.insurance.company'].with_user(self.user_billing).create({'name': 'Nope'})
        # Billing officer can access billing, opd, and ipd reports, but not lab reports
        self.env['hospital.report'].with_user(self.user_billing)._check_report_access('billing')
        self.env['hospital.report'].with_user(self.user_billing)._check_report_access('opd')
        self.env['hospital.report'].with_user(self.user_billing)._check_report_access('ipd')
        with self.assertRaises(AccessError):
            self.env['hospital.report'].with_user(self.user_billing)._check_report_access('lab')

    def test_lab_tech_report_access(self) -> None:
        self.env['hospital.report'].with_user(self.user_lab_tech)._check_report_access('lab')
        for report_type in ('billing', 'opd', 'ipd'):
            with self.subTest(report_type=report_type):
                with self.assertRaises(AccessError):
                    self.env['hospital.report'].with_user(self.user_lab_tech)._check_report_access(report_type)

    def test_report_types_per_role(self) -> None:
        Report = self.env['hospital.report']
        expected_roles = {
            self.user_manager: ['billing', 'opd', 'ipd', 'lab'],
            self.user_system: ['billing', 'opd', 'ipd', 'lab'],
            self.user_billing: ['billing', 'opd', 'ipd'],
            self.user_doctor: ['opd', 'ipd', 'lab'],
            self.user_nurse: ['opd', 'ipd', 'lab'],
            self.user_receptionist: ['opd', 'ipd'],
            self.user_lab_tech: ['lab'],
        }
        for user, expected in expected_roles.items():
            with self.subTest(user=user.login):
                config = Report.with_user(user).get_report_config()
                self.assertEqual([t['value'] for t in config['types']], expected)
        # Pharmacist has no report access at all
        with self.assertRaises(AccessError):
            Report.with_user(self.user_pharmacist).get_report_config()

    def test_report_menu_restricted(self) -> None:
        menu = self.env.ref('medico_hospital_management.menu_hospital_reports')
        allowed_roles = (
            self.user_manager, self.user_system, self.user_billing,
            self.user_doctor, self.user_nurse, self.user_receptionist,
            self.user_lab_tech,
        )
        for user in allowed_roles:
            with self.subTest(user=user.login, expected=True):
                self.assertTrue(bool(menu.group_ids & user.all_group_ids))
        # Pharmacist should not have access to Reports root menu
        self.assertFalse(bool(menu.group_ids & self.user_pharmacist.all_group_ids))

        # Billing sub-menu is visible to Billing and Manager, but not Doctor or Lab Tech
        billing_menu = self.env.ref('medico_hospital_management.menu_hospital_report_billing')
        self.assertTrue(bool(billing_menu.group_ids & self.user_billing.all_group_ids))
        self.assertTrue(bool(billing_menu.group_ids & self.user_manager.all_group_ids))
        self.assertFalse(bool(billing_menu.group_ids & self.user_doctor.all_group_ids))
        self.assertFalse(bool(billing_menu.group_ids & self.user_lab_tech.all_group_ids))

        # Lab sub-menu is visible to Lab Tech and Doctor, but not Billing or Receptionist
        lab_menu = self.env.ref('medico_hospital_management.menu_hospital_report_lab')
        self.assertTrue(bool(lab_menu.group_ids & self.user_lab_tech.all_group_ids))
        self.assertTrue(bool(lab_menu.group_ids & self.user_doctor.all_group_ids))
        self.assertFalse(bool(lab_menu.group_ids & self.user_billing.all_group_ids))
        self.assertFalse(bool(lab_menu.group_ids & self.user_receptionist.all_group_ids))

    def test_manager_full_control(self) -> None:
        env = self.env(user=self.user_manager)
        patient = env['hospital.patient'].create({'name': 'Mgr Patient', 'gender': 'female'})
        ward = env['hospital.ward'].create({'name': 'Mgr Ward'})
        env['hospital.insurance.company'].create({'name': 'Mgr Insurer'}).unlink()
        patient.unlink()
        ward.unlink()
        self.assertFalse(patient.exists())
        self.assertFalse(ward.exists())


class TestHospitalRecordRules(HospitalTestCommon):
    """Doctor-personal record rules, staff-wide rules and the wizard owner rule."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.appt_1 = cls.env['hospital.appointment'].create({
            'patient_id': cls.patient.id, 'doctor_id': cls.doctor.id,
            'appointment_date': cls.today, 'appointment_time': 7.0,
        })
        cls.appt_2 = cls.env['hospital.appointment'].create({
            'patient_id': cls.patient.id, 'doctor_id': cls.doctor_2.id,
            'appointment_date': cls.today, 'appointment_time': 7.5,
        })
        cls.records = {}
        for key, doctor in (('own', cls.doctor), ('other', cls.doctor_2)):
            cls.records[key] = {
                'hospital.appointment': cls.appt_1 if key == 'own' else cls.appt_2,
                'hospital.opd': cls.env['hospital.opd'].create({
                    'patient_id': cls.patient.id, 'doctor_id': doctor.id,
                }),
                'hospital.ipd': cls.env['hospital.ipd'].create({
                    'patient_id': cls.patient.id, 'doctor_id': doctor.id,
                    'ward_id': cls.ward.id, 'bed_id': cls.bed_1.id, 'admission_reason': 'Obs',
                }),
                'hospital.prescription': cls.env['hospital.prescription'].create({
                    'patient_id': cls.patient.id, 'doctor_id': doctor.id,
                }),
                'hospital.lab.request': cls.env['hospital.lab.request'].create({
                    'patient_id': cls.patient.id, 'doctor_id': doctor.id,
                }),
                'hospital.lab.result': cls.env['hospital.lab.result'].create({
                    'request_id': cls.env['hospital.lab.request'].create({
                        'patient_id': cls.patient.id, 'doctor_id': doctor.id,
                    }).id,
                    'test_type_id': cls.test_cbc.id,
                }),
                'hr.employee': doctor,
            }

    def _visible(self, user, model: str, records):
        return self.env[model].with_user(user).search([('id', 'in', records.ids)])

    def test_doctor_sees_only_own_records(self) -> None:
        # The clinical models are filtered to the doctor's own records.
        # hr.employee is not: a doctor has to read every doctor to see who
        # is on a record, which is what core already grants every internal
        # user through hr.employee.public - so it is checked separately in
        # test_doctor_reads_every_doctor_but_writes_only_their_own.
        for model in self.records['own']:
            if model == 'hr.employee':
                continue
            with self.subTest(model=model):
                own, other = self.records['own'][model], self.records['other'][model]
                visible = self._visible(self.user_doctor, model, own | other)
                self.assertEqual(visible, own)

    def test_doctor_reads_every_doctor_but_writes_only_their_own(self) -> None:
        own, other = self.records['own']['hr.employee'], self.records['other']['hr.employee']
        self.assertEqual(self._visible(self.user_doctor, 'hr.employee', own | other), own | other)
        own.with_user(self.user_doctor).write({'qualification': 'MBBS'})
        with self.assertRaises(AccessError):
            other.with_user(self.user_doctor).write({'qualification': 'MBBS'})

    def test_doctor_cannot_read_or_write_other_doctor_record(self) -> None:
        for model in ('hospital.appointment', 'hospital.opd', 'hospital.ipd',
                      'hospital.prescription', 'hospital.lab.request', 'hospital.lab.result'):
            with self.subTest(model=model):
                record = self.records['other'][model]
                other = record.with_user(self.user_doctor)
                with self.assertRaises(AccessError):
                    other.read(['id'])
                with self.assertRaises(AccessError):
                    other.write({'notes': 'x'} if 'notes' in record._fields else {'state': record.state})

    def test_doctor_cannot_create_for_other_doctor(self) -> None:
        OPD = self.env['hospital.opd'].with_user(self.user_doctor)
        own = OPD.create({'patient_id': self.patient.id, 'doctor_id': self.doctor.id})
        self.assertEqual(own.doctor_id, self.doctor)
        with self.assertRaises((AccessError, UserError)):
            OPD.create({'patient_id': self.patient.id, 'doctor_id': self.doctor_2.id})

    def test_staff_rules_see_every_doctor(self) -> None:
        cases = {
            'hospital.appointment': (self.user_receptionist, self.user_nurse, self.user_manager),
            'hospital.opd': (self.user_receptionist, self.user_nurse, self.user_manager),
            'hospital.ipd': (self.user_receptionist, self.user_nurse, self.user_manager),
            'hospital.prescription': (self.user_pharmacist, self.user_nurse, self.user_manager),
            'hospital.lab.request': (self.user_lab_tech, self.user_nurse, self.user_manager),
            'hospital.lab.result': (self.user_lab_tech, self.user_nurse, self.user_manager),
            'hr.employee': (self.user_receptionist, self.user_billing, self.user_manager),
        }
        for model, users in cases.items():
            both = self.records['own'][model] | self.records['other'][model]
            for user in users:
                with self.subTest(model=model, user=user.login):
                    self.assertEqual(self._visible(user, model, both), both)

    def test_nurse_cannot_create_ipd(self) -> None:
        """Verify nurses have read/update access to IPD but cannot create new admissions."""
        IpdNurse = self.env['hospital.ipd'].with_user(self.user_nurse)
        self.assertFalse(IpdNurse.has_access('create'))
        with self.assertRaises(AccessError):
            IpdNurse.check_access('create')


class TestHospitalMultiCompany(HospitalTestCommon):
    """Global multi-company rules isolate hospital data per company."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        env2 = cls.env['hospital.patient'].with_company(cls.company_2).env
        cls.patient_c2 = env2['hospital.patient'].create({'name': 'C2 Patient', 'gender': 'male'})
        cls.doctor_c2 = env2['hr.employee'].create({'name': 'Dr. C2', 'hospital_role': 'doctor'})
        cls.ward_c2 = env2['hospital.ward'].create({'name': 'C2 Ward'})
        cls.bed_c2 = env2['hospital.bed'].create({'name': 'C2-B1', 'ward_id': cls.ward_c2.id})
        cls.opd_c2 = env2['hospital.opd'].create({'patient_id': cls.patient_c2.id, 'doctor_id': cls.doctor_c2.id})
        cls.manager_both = new_test_user(
            cls.env, login='hms_manager_both', password='hms_manager_both',
            groups='medico_hospital_management.group_hospital_manager',
            company_id=cls.company.id,
            company_ids=[Command.set((cls.company | cls.company_2).ids)],
        )

    def test_records_get_company_2(self) -> None:
        self.assertEqual(self.patient_c2.company_id, self.company_2)
        self.assertEqual(self.bed_c2.company_id, self.company_2)
        self.assertEqual(self.doctor_c2.employee_id.company_id, self.company_2)

    def test_single_company_user_cannot_see_other_company(self) -> None:
        for record in (self.patient_c2, self.doctor_c2, self.ward_c2, self.bed_c2, self.opd_c2):
            with self.subTest(model=record._name):
                found = self.env[record._name].with_user(self.user_manager).search([('id', '=', record.id)])
                self.assertFalse(found)
                with self.assertRaises(AccessError):
                    record.with_user(self.user_manager).read(['display_name'])

    def test_multi_company_user_sees_allowed_companies_only(self) -> None:
        Patient = self.env['hospital.patient'].with_user(self.manager_both)
        ids = (self.patient | self.patient_c2).ids
        only_c1 = Patient.with_context(allowed_company_ids=[self.company.id]).search([('id', 'in', ids)])
        self.assertEqual(only_c1, self.patient)
        both = Patient.with_context(
            allowed_company_ids=[self.company.id, self.company_2.id],
        ).search([('id', 'in', ids)])
        self.assertEqual(both, self.patient | self.patient_c2)
