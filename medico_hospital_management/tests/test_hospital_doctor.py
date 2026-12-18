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

from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError

from .common import HospitalTestCommon


class TestHospitalDoctor(HospitalTestCommon):
    """Doctors are employees holding the Doctor hospital role: the staff
    reference, the medical profile, counts and deletion guards."""

    def test_staff_ref_generated(self) -> None:
        self.assertTrue(self.doctor.hospital_ref.startswith('HMS/'))
        self.assertNotEqual(self.doctor.hospital_ref, self.doctor_2.hospital_ref)

    def test_staff_ref_only_for_hospital_staff(self) -> None:
        plain = self.env['hr.employee'].create({'name': 'Accountant HMS'})
        self.assertFalse(plain.hospital_ref)
        plain.hospital_role = 'billing'
        self.assertTrue(plain.hospital_ref)

    def test_staff_ref_is_kept_across_role_changes(self) -> None:
        ref = self.doctor_free.hospital_ref
        self.doctor_free.hospital_role = 'nurse'
        self.doctor_free.hospital_role = 'doctor'
        self.assertEqual(self.doctor_free.hospital_ref, ref)

    def test_doctor_user_is_the_employee_user(self) -> None:
        self.assertEqual(self.doctor.user_id, self.user_doctor)
        self.assertTrue(self.user_doctor.has_group('medico_hospital_management.group_hospital_doctor'))

    def test_medical_profile_lives_on_the_employee(self) -> None:
        self.assertEqual(self.doctor.specialization_ids, self.specialization)
        self.assertEqual(self.doctor.qualification, 'MBBS, MD')
        self.assertEqual(self.doctor.consultation_fee, 500.0)
        self.assertEqual(self.doctor.hospital_currency_id, self.doctor.company_id.currency_id)

    def test_doctor_appointment_count(self) -> None:
        self._create_appointment()
        self._create_appointment(patient_id=self.patient_2.id)
        self.assertEqual(self.doctor.appointment_count, 2)
        self.assertEqual(self.doctor_2.appointment_count, 0)

    def test_non_manager_cannot_assign_a_role(self) -> None:
        with self.assertRaises(AccessError):
            self.env['hr.employee'].with_user(self.user_doctor).create({
                'name': 'Dr. Sneaky', 'hospital_role': 'doctor',
            })

    def test_manager_can_assign_a_role(self) -> None:
        user = self._create_user('hms_doc_by_mgr', 'nurse')
        doctor = self.env['hr.employee'].with_user(self.user_manager).create({
            'name': 'Dr. Linked', 'hospital_role': 'doctor', 'user_id': user.id,
        })
        self.assertEqual(doctor.user_id, user)
        self.assertTrue(user.has_group('medico_hospital_management.group_hospital_doctor'))

    def test_doctor_without_records_can_be_deleted(self) -> None:
        doctor = self.env['hr.employee'].create({'name': 'Dr. Temp', 'hospital_role': 'doctor'})
        doctor.unlink()
        self.assertFalse(doctor.exists())

    def test_doctor_with_records_cannot_be_deleted(self) -> None:
        cases = {
            'appointments': lambda d: self._create_appointment(doctor_id=d.id),
            'OPD consultations': lambda d: self._create_opd(doctor_id=d.id),
            'IPD admissions': lambda d: self._create_ipd(doctor_id=d.id),
            'prescriptions': lambda d: self._create_prescription(doctor_id=d.id),
            'lab requests': lambda d: self._create_lab_request(doctor_id=d.id),
        }
        for label, make_record in cases.items():
            with self.subTest(label=label):
                doctor = self.env['hr.employee'].create({
                    'name': f'Dr. {label}', 'hospital_role': 'doctor',
                })
                make_record(doctor)
                with self.assertRaisesRegex(UserError, label):
                    doctor.unlink()

    def test_doctor_actions(self) -> None:
        action = self.doctor.action_view_appointments()
        self.assertEqual(action['res_model'], 'hospital.appointment')
        self.assertEqual(action['domain'], [('doctor_id', '=', self.doctor.id)])
        self.assertEqual(action['context'], {'default_doctor_id': self.doctor.id})


class TestHospitalEmployeeRole(HospitalTestCommon):
    """hr.employee.hospital_role grants the matching access group."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.staff_user = cls.env['res.users'].create({
            'name': 'Role Target', 'login': 'hms_role_target',
            'group_ids': [(6, 0, [cls.env.ref('base.group_user').id])],
        })
        cls.employee = cls.env['hr.employee'].create({'name': 'Role Target', 'user_id': cls.staff_user.id})
        cls.group_nurse = cls.env.ref('medico_hospital_management.group_hospital_nurse')
        cls.group_billing = cls.env.ref('medico_hospital_management.group_hospital_billing')
        cls.group_doctor = cls.env.ref('medico_hospital_management.group_hospital_doctor')

    def test_role_grants_group(self) -> None:
        self.employee.hospital_role = 'nurse'
        self.assertIn(self.group_nurse, self.staff_user.group_ids)

    def test_role_change_moves_group(self) -> None:
        self.employee.hospital_role = 'nurse'
        self.employee.hospital_role = 'billing'
        self.assertNotIn(self.group_nurse, self.staff_user.group_ids)
        self.assertIn(self.group_billing, self.staff_user.group_ids)

    def test_role_follows_user_change(self) -> None:
        self.employee.hospital_role = 'nurse'
        other = self.env['res.users'].create({
            'name': 'Other Target', 'login': 'hms_role_other',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
        })
        self.employee.user_id = other
        self.assertNotIn(self.group_nurse, self.staff_user.group_ids)
        self.assertIn(self.group_nurse, other.group_ids)

    def test_doctor_role_grants_the_doctor_group(self) -> None:
        self.employee.hospital_role = 'doctor'
        self.assertIn(self.group_doctor, self.staff_user.group_ids)
        self.employee.hospital_role = 'nurse'
        self.assertNotIn(self.group_doctor, self.staff_user.group_ids)

    def test_only_manager_assigns_roles(self) -> None:
        hr_officer = self.env['res.users'].create({
            'name': 'HR Officer', 'login': 'hms_hr_officer',
            'group_ids': [(6, 0, [self.env.ref('hr.group_hr_user').id])],
        })
        with self.assertRaises(AccessError):
            self.employee.with_user(hr_officer).hospital_role = 'manager'
        self.employee.with_user(self.user_manager).hospital_role = 'receptionist'
        self.assertTrue(self.staff_user.has_group('medico_hospital_management.group_hospital_receptionist'))


class TestHospitalEmployeeAccess(HospitalTestCommon):
    """Clinical roles read the employee behind a doctor; they do not get to
    rewrite it, and the HR-private fields stay out of reach."""

    def test_clinical_roles_can_read_doctors(self) -> None:
        for user in (self.user_receptionist, self.user_nurse, self.user_lab_tech,
                     self.user_pharmacist, self.user_billing):
            with self.subTest(login=user.login):
                doctor = self.doctor.with_user(user)
                self.assertEqual(doctor.name, 'Dr. Ada HMS')
                self.assertEqual(doctor.consultation_fee, 500.0)

    def test_clinical_roles_cannot_write_doctors(self) -> None:
        with self.assertRaises(AccessError):
            self.doctor.with_user(self.user_receptionist).write({'qualification': 'Hacked'})

    def test_doctor_can_edit_own_employee_only(self) -> None:
        self.doctor.with_user(self.user_doctor).write({'qualification': 'MBBS, MD, DM'})
        self.assertEqual(self.doctor.qualification, 'MBBS, MD, DM')
        with self.assertRaises(AccessError):
            self.doctor_2.with_user(self.user_doctor).write({'qualification': 'Nope'})

    def test_doctor_cannot_promote_themselves(self) -> None:
        with self.assertRaises(AccessError):
            self.doctor.with_user(self.user_doctor).write({'hospital_role': 'manager'})


class TestHospitalBookingSlots(HospitalTestCommon):
    """Bookable times come from the employee's Working Schedule."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # A fixed timezone keeps the float hours deterministic, since the
        # slots come back in the reading user's timezone.
        cls.env.user.tz = 'Europe/Brussels'
        cls.doctor.resource_id.tz = 'Europe/Brussels'
        # Tuesdays and Thursdays, 14:00-17:00.
        cls.part_time = cls.env['resource.calendar'].create({
            'name': 'Tue/Thu afternoons',
            'attendance_ids': [Command.clear()] + [
                Command.create({
                    'dayofweek': dayofweek, 'hour_from': 14.0, 'hour_to': 17.0,
                    'day_period': 'afternoon',
                })
                for dayofweek in ('1', '3')
            ],
        })
        cls.doctor.resource_calendar_id = cls.part_time
        # A Monday, so the week below covers one of each day.
        cls.week_start = date(2026, 10, 26)
        cls.week_end = cls.week_start + timedelta(days=6)

    def _slots(self, employee=None, **kwargs):
        employee = employee or self.doctor
        return employee.get_hospital_booking_slots(
            str(self.week_start), str(self.week_end), **kwargs
        )[employee.id]

    def test_slots_follow_the_working_schedule(self) -> None:
        slots = self._slots()
        self.assertEqual(sorted(slots), ['2026-10-27', '2026-10-29'],
                         "only the scheduled days are bookable")
        self.assertEqual(slots['2026-10-27'], [14.0, 14.5, 15.0, 15.5, 16.0, 16.5])

    def test_only_whole_slots_are_offered(self) -> None:
        # 14:00-15:15 fits two half hours; the trailing quarter is not one.
        self.part_time.attendance_ids.filtered(lambda a: a.dayofweek == '1').hour_to = 15.25
        self.assertEqual(self._slots()['2026-10-27'], [14.0, 14.5])

    def test_slot_length_is_configurable(self) -> None:
        self.assertEqual(
            self._slots(slot_minutes=60)['2026-10-27'], [14.0, 15.0, 16.0]
        )

    def test_slots_start_where_the_schedule_does(self) -> None:
        self.part_time.attendance_ids.filtered(lambda a: a.dayofweek == '1').hour_from = 14.25
        self.assertEqual(self._slots()['2026-10-27'], [14.25, 14.75, 15.25, 15.75, 16.25])

    def test_time_off_removes_its_slots(self) -> None:
        self.env['resource.calendar.leaves'].create({
            'name': 'Conference',
            'calendar_id': self.part_time.id,
            'resource_id': self.doctor.resource_id.id,
            'date_from': '2026-10-27 00:00:00',
            'date_to': '2026-10-27 23:59:59',
        })
        slots = self._slots()
        self.assertNotIn('2026-10-27', slots, "a day off is not bookable")
        self.assertIn('2026-10-29', slots, "the other scheduled day is untouched")

    def test_employee_without_a_schedule_falls_back_to_a_default_day(self) -> None:
        # No calendar means "fully flexible" to the resource layer, which
        # would otherwise offer midnight to midnight.
        self.doctor_2.resource_calendar_id = False
        self.doctor_2.resource_id.tz = 'Europe/Brussels'
        day = self._slots(self.doctor_2)['2026-10-26']
        self.assertEqual((day[0], day[-1]), (8.0, 17.5))

    def test_slots_are_per_employee(self) -> None:
        self.doctor_2.resource_calendar_id = self.part_time
        self.doctor_2.resource_id.tz = 'Europe/Brussels'
        slots = (self.doctor | self.doctor_2).get_hospital_booking_slots(
            str(self.week_start), str(self.week_end)
        )
        self.assertEqual(set(slots), {self.doctor.id, self.doctor_2.id})
        self.assertEqual(slots[self.doctor.id], slots[self.doctor_2.id])

    def test_reader_needs_access_to_the_employees(self) -> None:
        # The schedule is read as superuser (time off is private), so the
        # employee check is what stops it being used to probe records.
        portal = self.env['res.users'].create({
            'name': 'Portal Probe', 'login': 'hms_portal_probe',
            'group_ids': [Command.set([self.env.ref('base.group_portal').id])],
        })
        with self.assertRaises(AccessError):
            self.doctor.with_user(portal).get_hospital_booking_slots(
                str(self.week_start), str(self.week_end)
            )

    def test_duplicate_specialization_prevented(self) -> None:
        self.env['hospital.specialization'].create({
            'name': 'Neurology Research',
            'code': 'NEUR',
        })
        with self.assertRaises(ValidationError):
            self.env['hospital.specialization'].create({
                'name': '  neurology research  ',
                'code': 'NEUR2',
            })
        with self.assertRaises(ValidationError):
            self.env['hospital.specialization'].create({
                'name': 'Neurology Different',
                'code': '  neur  ',
            })

    def test_assigning_hospital_role_on_user_syncs_to_employee(self) -> None:
        # Create user with a hospital role group
        group_pharma = self.env.ref('medico_hospital_management.group_hospital_pharmacist')
        group_nurse = self.env.ref('medico_hospital_management.group_hospital_nurse')
        user = self.env['res.users'].create({
            'name': 'Pharmacist John',
            'login': 'pharma_john',
            'group_ids': [Command.set([self.env.ref('base.group_user').id, group_pharma.id])],
        })
        self.assertTrue(user.employee_ids, "An employee should automatically be created for the hospital user")
        employee = user.employee_ids[0]
        self.assertEqual(employee.hospital_role, 'pharmacist')
        self.assertTrue(employee.hospital_ref.startswith('HMS/'))

        # Switch role on user
        user.write({
            'group_ids': [Command.unlink(group_pharma.id), Command.link(group_nurse.id)],
        })
        self.assertEqual(employee.hospital_role, 'nurse')

        # Remove hospital role from user
        user.write({
            'group_ids': [Command.unlink(group_nurse.id)],
        })
        self.assertFalse(employee.hospital_role)

    def test_hospital_role_department_auto_population(self) -> None:
        """Setting hospital_role should auto-populate the matching default department."""
        dept_doctors = self.env.ref('medico_hospital_management.dept_doctors')
        dept_admin = self.env.ref('hr.dep_administration')
        dept_nursing = self.env.ref('medico_hospital_management.dept_nursing')

        # 1. Existing doctor in setup should have been populated with dept_doctors
        self.assertEqual(self.doctor.department_id, dept_doctors)

        # 2. Creating a receptionist should auto-populate Administration department
        receptionist = self.env['hr.employee'].create({
            'name': 'Test Receptionist',
            'hospital_role': 'receptionist',
        })
        self.assertEqual(receptionist.department_id, dept_admin)

        # 3. Creating a nurse should auto-populate Nursing department
        nurse = self.env['hr.employee'].create({
            'name': 'Test Nurse',
            'hospital_role': 'nurse',
        })
        self.assertEqual(nurse.department_id, dept_nursing)

        # 4. Explicit department should be preserved
        custom_dept = self.env['hr.department'].create({'name': 'Pediatric Surgery'})
        custom_doctor = self.env['hr.employee'].create({
            'name': 'Dr. Custom Dept',
            'hospital_role': 'doctor',
            'department_id': custom_dept.id,
        })
        self.assertEqual(custom_doctor.department_id, custom_dept)

        # 5. Onchange behavior
        new_emp = self.env['hr.employee'].new({'hospital_role': 'doctor'})
        new_emp._onchange_hospital_role_department()
        self.assertEqual(new_emp.department_id, dept_doctors)

        new_emp.hospital_role = 'receptionist'
        new_emp._onchange_hospital_role_department()
        self.assertEqual(new_emp.department_id, dept_admin)


