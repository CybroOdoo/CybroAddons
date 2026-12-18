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

from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError
from odoo.tools import mute_logger

from .common import HospitalTestCommon


class TestHospitalLabRequest(HospitalTestCommon):
    """Lab request workflow: request -> sample -> processing -> results."""

    def _run_to(self, request, state: str):
        steps = {
            'requested': ('action_request',),
            'sample_collected': ('action_request', 'action_collect_sample'),
            'in_progress': ('action_request', 'action_collect_sample', 'action_start_processing'),
            'done': ('action_request', 'action_collect_sample', 'action_start_processing', 'action_done'),
        }
        for method in steps[state]:
            getattr(request, method)()
        self.assertEqual(request.state, state)
        return request

    def test_reference_sequence(self) -> None:
        self.assertTrue(self._create_lab_request().name.startswith('LAB/'))

    def test_request_requires_tests(self) -> None:
        request = self._create_lab_request(test_types=self.env['hospital.lab.test.type'])
        with self.assertRaisesRegex(UserError, "at least one test"):
            request.action_request()
        with self.assertRaisesRegex(UserError, "at least one test"):
            request.action_collect_sample()

    def test_collect_sample_generates_result_lines(self) -> None:
        request = self._create_lab_request(test_types=self.test_cbc | self.test_glucose)
        self._run_to(request, 'sample_collected')
        self.assertTrue(request.sample_collected_at)
        self.assertEqual(request.test_ids.test_type_id, self.test_cbc | self.test_glucose)

    def test_collect_sample_does_not_duplicate_existing_results(self) -> None:
        request = self._create_lab_request(test_types=self.test_cbc | self.test_glucose)
        request.test_ids = [Command.create({'test_type_id': self.test_cbc.id, 'result_numeric': 6.0})]
        request.action_collect_sample()
        self.assertEqual(len(request.test_ids), 2)
        self.assertEqual(request.test_ids.filtered(lambda t: t.test_type_id == self.test_cbc).result_numeric, 6.0)

    def test_full_workflow_sets_result_date(self) -> None:
        request = self._run_to(self._create_lab_request(), 'done')
        self.assertEqual(request.result_date, self.today)

    def test_transitions_require_previous_step(self) -> None:
        request = self._create_lab_request()
        request.action_start_processing()
        request.action_done()
        self.assertEqual(request.state, 'draft')

    def test_cancel(self) -> None:
        request = self._run_to(self._create_lab_request(), 'in_progress')
        request.action_cancel()
        self.assertEqual(request.state, 'cancelled')
        done = self._run_to(self._create_lab_request(), 'done')
        done.action_cancel()
        self.assertEqual(done.state, 'done', "finalized results cannot be cancelled")

    def test_unlink_guards(self) -> None:
        request = self._run_to(self._create_lab_request(), 'done')
        with self.assertRaisesRegex(UserError, "finalized"):
            request.test_ids.unlink()
        with self.assertRaisesRegex(UserError, "Cancel it first"):
            request.unlink()
        draft = self._create_lab_request()
        draft.unlink()
        self.assertFalse(draft.exists())

    def test_create_invoice_one_line_per_result(self) -> None:
        request = self._run_to(self._create_lab_request(test_types=self.test_cbc | self.test_glucose), 'done')
        invoice = self.env['account.move'].browse(request.action_create_invoice()['res_id'])
        self.assertEqual(invoice.hospital_billing_type, 'lab')
        self.assertEqual(invoice.hospital_lab_request_id, request)
        self.assertEqual(sorted(invoice.invoice_line_ids.mapped('price_unit')), [150.0, 300.0])
        self.assertEqual(invoice.amount_untaxed, 450.0)
        self.assertEqual(request.invoice_count, 1)
        self.assertEqual(request.action_view_invoices()['domain'], [('hospital_lab_request_id', '=', request.id)])

    def test_visit_domains_need_patient_and_doctor(self) -> None:
        request = self.env['hospital.lab.request'].new({'patient_id': self.patient.id})
        self.assertEqual(request.opd_domain, [['id', 'in', []]])
        request.doctor_id = self.doctor
        self.assertIn(['state', '=', 'in_progress'], request.opd_domain)
        self.assertIn(['state', '=', 'admitted'], request.ipd_domain)

    def test_lab_tech_processes_request(self) -> None:
        request = self._create_lab_request()
        request.action_request()
        as_tech = request.with_user(self.user_lab_tech)
        as_tech.action_collect_sample()
        as_tech.action_start_processing()
        as_tech.test_ids.write({'result_numeric': 5.5, 'result_value': '5.5'})
        as_tech.action_done()
        self.assertEqual(request.state, 'done')
        self.assertEqual(request.test_ids.result_status, 'normal')

    def test_doctor_default_and_friendly_error(self) -> None:
        """Doctors auto-default to their own profile, and attempting to select another doctor raises UserError."""
        # 1. default_get auto-populates own doctor
        defaults = self.env['hospital.lab.request'].with_user(self.user_doctor).default_get(['doctor_id'])
        self.assertEqual(defaults.get('doctor_id'), self.doctor.id)

        # 2. Creating with another doctor raises friendly UserError
        with self.assertRaisesRegex(UserError, "Doctors can only create lab requests under their own profile"):
            self.env['hospital.lab.request'].with_user(self.user_doctor).create({
                'patient_id': self.patient.id,
                'doctor_id': self.doctor_2.id,
                'test_type_ids': [Command.link(self.test_cbc.id)],
            })

        # 3. Manager can create for any doctor
        req_mgr = self.env['hospital.lab.request'].with_user(self.user_manager).create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor_2.id,
            'test_type_ids': [Command.link(self.test_cbc.id)],
        })
        self.assertEqual(req_mgr.doctor_id, self.doctor_2)

        # 4. Doctor cannot reassign to another doctor
        req_doc = self.env['hospital.lab.request'].with_user(self.user_doctor).create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'test_type_ids': [Command.link(self.test_cbc.id)],
        })
        with self.assertRaisesRegex(UserError, "Doctors can only manage lab requests under their own profile"):
            req_doc.with_user(self.user_doctor).write({'doctor_id': self.doctor_2.id})


class TestHospitalLabResult(HospitalTestCommon):
    """Result classification against the test type's normal range."""

    def _status(self, value: float, test_type=None) -> str:
        request = self._create_lab_request()
        result = self.env['hospital.lab.result'].create({
            'request_id': request.id,
            'test_type_id': (test_type or self.test_cbc).id,
            'result_numeric': value,
        })
        return result.result_status

    def test_result_status_bands(self) -> None:
        # WBC normal range 4 - 11: critical below 3.2 / above 13.2.
        expected = {
            3.0: 'critical',
            3.2: 'low',
            3.9: 'low',
            4.0: 'normal',
            7.5: 'normal',
            11.0: 'normal',
            12.0: 'high',
            13.2: 'high',
            13.3: 'critical',
        }
        for value, status in expected.items():
            with self.subTest(value=value):
                self.assertEqual(self._status(value), status)

    def test_result_without_range_is_normal(self) -> None:
        test_type = self.env['hospital.lab.test.type'].create({'name': 'HMS Free Text', 'code': 'HMS-T-FREE'})
        self.assertEqual(self._status(9999.0, test_type), 'normal')

    def test_status_recomputed_on_change(self) -> None:
        request = self._create_lab_request()
        result = self.env['hospital.lab.result'].create({
            'request_id': request.id, 'test_type_id': self.test_cbc.id, 'result_numeric': 7.0,
        })
        self.assertEqual(result.result_status, 'normal')
        result.result_numeric = 20.0
        self.assertEqual(result.result_status, 'critical')

    def test_related_unit_and_range(self) -> None:
        request = self._create_lab_request()
        result = self.env['hospital.lab.result'].create({
            'request_id': request.id, 'test_type_id': self.test_glucose.id,
        })
        self.assertEqual((result.unit, result.reference_range), ('mg/dL', '70 - 100'))
        self.assertEqual(result.company_id, request.company_id)

    def test_display_name_and_related_fields(self) -> None:
        request = self._create_lab_request()
        result = self.env['hospital.lab.result'].create({
            'request_id': request.id,
            'test_type_id': self.test_cbc.id,
            'result_numeric': 5.0,
        })
        # Friendly clinical display name instead of technical hospital.lab.result,ID
        expected_name = f"{request.name} - {self.test_cbc.name}"
        self.assertEqual(result.display_name, expected_name)
        self.assertNotIn("hospital.lab.result", result.display_name)

        # Related fields from lab request
        self.assertEqual(result.patient_id, request.patient_id)
        self.assertEqual(result.doctor_id, request.doctor_id)
        self.assertEqual(result.date, request.date)
        self.assertEqual(result.request_state, request.state)

        # Action to open parent request
        action = result.action_open_request()
        self.assertEqual(action.get('res_id'), request.id)
        self.assertEqual(action.get('res_model'), 'hospital.lab.request')


class TestHospitalLabTestType(HospitalTestCommon):

    def test_code_unique(self) -> None:
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            self.env['hospital.lab.test.type'].create({'name': 'Dup', 'code': 'HMS-T-WBC'})
            self.env.flush_all()

    def test_used_type_cannot_be_deleted(self) -> None:
        request = self._create_lab_request()
        request.action_collect_sample()
        with self.assertRaisesRegex(UserError, "used in lab"):
            self.test_cbc.unlink()
        unused = self.env['hospital.lab.test.type'].create({'name': 'HMS Unused', 'code': 'HMS-T-UNU'})
        unused.unlink()
        self.assertFalse(unused.exists())
