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
"""Shared fixtures for the medico_hospital_management test suite.

Every record the tests rely on is created here (no dependency on demo
data), and every search in the tests is scoped to these records so the
suite passes both with and without demo data loaded.
"""
from __future__ import annotations

from odoo import Command, fields
from odoo.tests import new_test_user
from odoo.tests.common import TransactionCase

GROUP_PREFIX = 'medico_hospital_management.group_hospital_'


class HospitalTestMixin:
    """Fixture builders usable from any test base (TransactionCase, HttpCase)."""

    _appointment_slot = 8.0

    @classmethod
    def _setup_hospital_fixtures(cls) -> None:
        env = cls.env
        cls.today = fields.Date.context_today(env['hospital.patient'])
        cls.company = env.company
        # Outgoing mail templates use the company/user address as sender.
        cls.company.email = cls.company.email or 'hospital@example.com'
        cls.company_2 = env['res.company'].create({'name': 'HMS Test Company 2'})
        cls._ensure_chart_of_accounts(cls.company)

        # === USERS: one per hospital role === #
        cls.user_receptionist = cls._create_user('hms_receptionist', 'receptionist')
        cls.user_nurse = cls._create_user('hms_nurse', 'nurse')
        cls.user_doctor = cls._create_user('hms_doctor', 'doctor')
        cls.user_doctor_2 = cls._create_user('hms_doctor_two', 'doctor')
        cls.user_lab_tech = cls._create_user('hms_lab_tech', 'lab_technician')
        cls.user_pharmacist = cls._create_user('hms_pharmacist', 'pharmacist')
        cls.user_billing = cls._create_user('hms_billing', 'billing')
        cls.user_manager = cls._create_user('hms_manager', 'manager')
        # Settings admin without any hospital role.
        cls.user_system = new_test_user(
            env, login='hms_sysadmin', groups='base.group_user,base.group_system',
            password='hms_sysadmin', company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

        # === MASTER DATA === #
        cls.specialization = env['hospital.specialization'].create({
            'name': 'HMS Test Cardiology', 'code': 'HMSCARD',
        })
        # Doctors are employees holding the Doctor hospital role - creating
        # the user's employee is what grants them the Doctor group.
        cls.doctor = env['hr.employee'].create({
            'name': 'Dr. Ada HMS',
            'hospital_role': 'doctor',
            'user_id': cls.user_doctor.id,
            'consultation_fee': 500.0,
            'specialization_ids': [Command.link(cls.specialization.id)],
            'qualification': 'MBBS, MD',
        })
        cls.doctor_2 = env['hr.employee'].create({
            'name': 'Dr. Bob HMS',
            'hospital_role': 'doctor',
            'user_id': cls.user_doctor_2.id,
            'consultation_fee': 300.0,
        })
        cls.doctor_free = env['hr.employee'].create({
            'name': 'Dr. Unlinked HMS',
            'hospital_role': 'doctor',
            'consultation_fee': 200.0,
        })

        cls.patient = env['hospital.patient'].create({
            'name': 'Alice HMS Patient',
            'gender': 'female',
            'phone': '+10000000001',
            'email': 'alice.hms@example.com',
            'date_of_birth': '1990-05-15',
        })
        cls.patient_2 = env['hospital.patient'].create({
            'name': 'Bruno HMS Patient',
            'gender': 'male',
        })

        cls.ward = env['hospital.ward'].create({
            'name': 'HMS Test Ward', 'code': 'HMSW', 'ward_type': 'general',
        })
        cls.bed_1, cls.bed_2, cls.bed_3 = env['hospital.bed'].create([
            {'name': 'HMS-B1', 'ward_id': cls.ward.id},
            {'name': 'HMS-B2', 'ward_id': cls.ward.id},
            {'name': 'HMS-B3', 'ward_id': cls.ward.id},
        ])

        cls.test_cbc = env['hospital.lab.test.type'].create({
            'name': 'HMS WBC Count', 'code': 'HMS-T-WBC', 'category': 'hematology',
            'normal_low': 4.0, 'normal_high': 11.0, 'unit': '10^9/L',
            'reference_range': '4 - 11', 'price': 300.0,
        })
        cls.test_glucose = env['hospital.lab.test.type'].create({
            'name': 'HMS Fasting Glucose', 'code': 'HMS-T-GLU', 'category': 'biochemistry',
            'normal_low': 70.0, 'normal_high': 100.0, 'unit': 'mg/dL',
            'reference_range': '70 - 100', 'price': 150.0,
        })

        cls.medicine = env['product.product'].create({
            'name': 'HMS Paracetamol 500mg', 'type': 'consu', 'lst_price': 25.0,
        })
        cls.medicine_2 = env['product.product'].create({
            'name': 'HMS Amoxicillin 250mg', 'type': 'consu', 'lst_price': 40.0,
        })

        cls.insurer = env['hospital.insurance.company'].create({
            'name': 'HMS Test Insurance', 'code': 'HMSINS', 'coverage_percentage': 70.0,
        })

    @classmethod
    def _ensure_chart_of_accounts(cls, company) -> None:
        """Hospital services are billed as customer invoices, which need a
        sales journal: databases installed without demo data only get their
        chart of accounts once the registry is fully loaded, i.e. after the
        at_install tests."""
        Journal = cls.env['account.journal']
        if not Journal.search_count([*Journal._check_company_domain(company), ('type', '=', 'sale')], limit=1):
            cls.env['account.chart.template'].try_loading('generic_coa', company=company, install_demo=False)

    @classmethod
    def _create_user(cls, login: str, role: str, company=None):
        company = company or cls.env.company
        return new_test_user(
            cls.env,
            login=login,
            password=login,
            groups=f'{GROUP_PREFIX}{role}',
            name=f'{login} user',
            email=f'{login}@example.com',
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
        )

    # ------------------------------------------------------------------ #
    # Record builders
    # ------------------------------------------------------------------ #

    @classmethod
    def _next_slot(cls) -> float:
        """Distinct appointment time per call: the patient/date/time conflict
        constraint would otherwise reject a second appointment."""
        cls._appointment_slot += 0.25
        return cls._appointment_slot

    def _create_appointment(self, **vals):
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'appointment_date': self.today,
            'appointment_time': self._next_slot(),
        }
        values.update(vals)
        return self.env['hospital.appointment'].create(values)

    def _create_opd(self, **vals):
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'date': self.today,
        }
        values.update(vals)
        return self.env['hospital.opd'].create(values)

    def _create_ipd(self, bed=None, **vals):
        bed = bed or self.bed_1
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'ward_id': bed.ward_id.id,
            'bed_id': bed.id,
            'admission_reason': 'Observation',
            'admission_date': fields.Datetime.to_datetime(self.today),
        }
        values.update(vals)
        return self.env['hospital.ipd'].create(values)

    def _create_prescription(self, lines=None, **vals):
        if lines is None:
            lines = [(self.medicine, 2.0)]
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'date': self.today,
            'line_ids': [
                Command.create({'product_id': product.id, 'quantity': qty, 'dosage': '1 tab'})
                for product, qty in lines
            ],
        }
        values.update(vals)
        return self.env['hospital.prescription'].create(values)

    def _create_lab_request(self, test_types=None, **vals):
        test_types = self.test_cbc if test_types is None else test_types
        values = {
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'date': self.today,
            'test_type_ids': [Command.set(test_types.ids)],
        }
        values.update(vals)
        return self.env['hospital.lab.request'].create(values)

    @classmethod
    def _create_invoice(cls, lines=None, **vals):
        """Draft hospital customer invoice for ``cls.patient``.

        ``lines`` are ``(label, quantity, price_unit)`` tuples (no taxes).
        """
        if lines is None:
            lines = [('Consultation', 1.0, 500.0)]
        patient = cls.env['hospital.patient'].browse(vals.get('hospital_patient_id', cls.patient.id))
        values = {
            'move_type': 'out_invoice',
            'partner_id': patient.partner_id.id,
            'hospital_patient_id': patient.id,
            'hospital_billing_type': 'opd',
            'invoice_date': cls.today,
            'invoice_line_ids': [
                Command.create({'name': name, 'quantity': qty, 'price_unit': price, 'tax_ids': []})
                for name, qty, price in lines
            ],
        }
        values.update(vals)
        return cls.env['account.move'].create(values)


class HospitalTestCommon(HospitalTestMixin, TransactionCase):
    """TransactionCase base with the full hospital fixture set."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.env = cls.env(context=dict(
            cls.env.context,
            mail_create_nolog=True,
            mail_notrack=True,
            no_reset_password=True,
        ))
        cls._setup_hospital_fixtures()
