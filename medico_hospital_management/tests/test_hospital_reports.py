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

from html import escape

from odoo.exceptions import UserError

from .common import HospitalTestCommon


class TestHospitalQwebReports(HospitalTestCommon):
    """QWeb reports render (HTML, so no wkhtmltopdf dependency) with record data."""

    def _render_html(self, report_xmlid: str, records) -> str:
        html, report_format = self.env['ir.actions.report']._render_qweb_html(report_xmlid, records.ids)
        self.assertEqual(report_format, 'html')
        return html.decode()

    def test_prescription_report(self) -> None:
        rx = self._create_prescription(lines=[(self.medicine, 2.0), (self.medicine_2, 1.0)])
        html = self._render_html('medico_hospital_management.action_report_hospital_prescription', rx)
        for expected in (rx.name, self.doctor.name, 'MBBS, MD', self.patient.name,
                         'HMS Paracetamol 500mg', 'HMS Amoxicillin 250mg'):
            self.assertIn(expected, html)

    def test_lab_request_report(self) -> None:
        request = self._create_lab_request(test_types=self.test_cbc | self.test_glucose)
        request.action_collect_sample()
        request.test_ids.filtered(lambda t: t.test_type_id == self.test_cbc).write({
            'result_numeric': 12.0, 'result_value': '12.0',
        })
        html = self._render_html('medico_hospital_management.action_report_hospital_lab_request', request)
        for expected in (request.name, self.patient.name, 'HMS WBC Count', 'HMS Fasting Glucose', '10^9/L'):
            self.assertIn(expected, html)

    def test_multiple_prescriptions_in_one_report(self) -> None:
        rx1 = self._create_prescription()
        rx2 = self._create_prescription(patient_id=self.patient_2.id)
        html = self._render_html('medico_hospital_management.action_report_hospital_prescription', rx1 | rx2)
        self.assertIn(rx1.name, html)
        self.assertIn(rx2.name, html)

    def test_report_actions_bound_to_models(self) -> None:
        for xmlid, model in (
            ('medico_hospital_management.action_report_hospital_prescription', 'hospital.prescription'),
            ('medico_hospital_management.action_report_hospital_lab_request', 'hospital.lab.request'),
            ('medico_hospital_management.action_report_hospital_ipd', 'hospital.ipd'),
            ('medico_hospital_management.action_report_hospital_opd', 'hospital.opd'),
            ('medico_hospital_management.action_report_hospital_online_consultation', 'hospital.online.consultation'),
            ('medico_hospital_management.action_report_hospital_appointment', 'hospital.appointment'),
            ('medico_hospital_management.action_report_hospital_referral', 'hospital.patient.referral'),
        ):
            report = self.env.ref(xmlid)
            self.assertEqual(report.model, model)
            self.assertEqual(report.binding_model_id.model, model)
            self.assertEqual(report.report_type, 'qweb-pdf')

    def test_ipd_report(self) -> None:
        ipd = self._create_ipd(diagnosis='Acute appendicitis')
        html = self._render_html('medico_hospital_management.action_report_hospital_ipd', ipd)
        for expected in (ipd.name, self.patient.name, self.doctor.name, ipd.ward_id.name, 'Acute appendicitis'):
            self.assertIn(expected, html)

    def test_opd_report(self) -> None:
        opd = self._create_opd(chief_complaint='Persistent cough', diagnosis='Bronchitis', temperature=37.5)
        html = self._render_html('medico_hospital_management.action_report_hospital_opd', opd)
        for expected in (opd.name, self.patient.name, self.doctor.name, 'Persistent cough', 'Bronchitis', '37.5'):
            self.assertIn(expected, html)

    def test_online_consultation_report(self) -> None:
        ocon = self.env['hospital.online.consultation'].create({
            'patient_id': self.patient.id,
            'doctor_id': self.doctor.id,
            'chief_complaint': 'Follow-up review',
            'diagnosis': 'Recovered',
        })
        html = self._render_html('medico_hospital_management.action_report_hospital_online_consultation', ocon)
        for expected in (ocon.name, self.patient.name, self.doctor.name, 'Follow-up review', 'Recovered'):
            self.assertIn(expected, html)

    def test_appointment_report(self) -> None:
        apt = self._create_appointment(chief_complaint='Routine checkup')
        html = self._render_html('medico_hospital_management.action_report_hospital_appointment', apt)
        for expected in (apt.name, self.patient.name, self.doctor.name, 'Routine checkup'):
            self.assertIn(expected, html)

    def test_referral_report(self) -> None:
        spec = self.env['hospital.specialization'].search([], limit=1)
        if not spec:
            spec = self.env['hospital.specialization'].create({'name': 'Cardiology'})
        ref = self.env['hospital.patient.referral'].create({
            'patient_id': self.patient.id,
            'referring_doctor_id': self.doctor.id,
            'specialization_id': spec.id,
            'reason': 'Specialist cardiac evaluation',
        })
        html = self._render_html('medico_hospital_management.action_report_hospital_referral', ref)
        for expected in (ref.name, self.patient.name, self.doctor.name, escape(spec.name), 'Specialist cardiac evaluation'):
            self.assertIn(expected, html)

    def test_summary_report_renders_rows_and_totals(self) -> None:
        invoice = self._create_invoice(
            lines=[('Surgery', 1.0, 1000.0)],
            hospital_insurance_company_id=self.insurer.id, hospital_insurance_coverage_pct=70.0,
        )
        invoice.action_post()
        report = self.env['ir.actions.report'].with_user(self.user_manager)
        html, _fmt = report._render_qweb_html(
            'medico_hospital_management.action_report_hospital_summary', [],
            data={'report_type': 'billing', 'filters': {
                'date_from': self.today, 'date_to': self.today,
                'patient': self.patient.name,
                'insurance_company_id': self.insurer.id,
            }},
        )
        html = html.decode()
        self.assertIn('Billing / Revenue', html)
        self.assertIn('Insurance Company: ', html)
        self.assertIn(self.insurer.name, html)
        self.assertIn(invoice.name, html)
        self.assertIn(invoice.hospital_split_move_id.name, html)
        self.assertIn('Total', html)

    def test_summary_report_values(self) -> None:
        visit = self._create_opd()
        parser = self.env[
            'report.medico_hospital_management.report_summary_document'
        ].with_user(self.user_manager)
        values = parser._get_report_values([], data={
            'report_type': 'opd',
            'filters': {'date_from': self.today, 'date_to': self.today, 'patient': self.patient.name},
        })
        self.assertEqual(values['doc_model'], 'hospital.report')
        self.assertEqual(values['title'], 'Patient Visit / OPD')
        self.assertEqual(values['totals']['count'], 1)
        # Every level already open: doctor, patient, then the visit itself.
        self.assertEqual(
            [row['label'] for row in values['rows']],
            [self.doctor.name, self.patient.name, visit.name],
        )
        self.assertTrue(callable(values['format_cell']))
        with self.assertRaisesRegex(UserError, "No report filters"):
            parser._get_report_values([])
