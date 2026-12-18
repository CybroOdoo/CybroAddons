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

import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from odoo import fields
from odoo.exceptions import AccessError, UserError

from ..models.hospital_report import FILTER_FIELDS
from .common import HospitalTestCommon


class HospitalReportCommon(HospitalTestCommon):
    """Shared helpers for the drill-down report model."""

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.today = fields.Date.from_string('2040-01-15')

    def _report(self, user=None):
        return self.env['hospital.report'].with_user(user or self.user_manager)

    def _filters(self, **overrides) -> dict:
        values = {'date_from': self.today, 'date_to': self.today}
        values.update(overrides)
        return values

    def _labels(self, rows) -> list[str]:
        return [row['label'] for row in rows]


class TestHospitalReportAccess(HospitalReportCommon):
    """Role-based report access checks."""

    def test_manager_and_admin_may_report(self) -> None:
        for user in (self.user_manager, self.user_system):
            with self.subTest(user=user.login):
                config = self._report(user).get_report_config()
                self.assertEqual(
                    [entry['value'] for entry in config['types']],
                    ['billing', 'opd', 'ipd', 'lab'],
                )
                for report_type in ('billing', 'opd', 'ipd', 'lab'):
                    self._report(user)._check_report_access(report_type)

    def test_role_based_report_permissions(self) -> None:
        # Pharmacist is refused everything
        with self.assertRaises(AccessError):
            self._report(self.user_pharmacist).get_report_config()
        for report_type in ('billing', 'opd', 'ipd', 'lab'):
            with self.assertRaises(AccessError):
                self._report(self.user_pharmacist).get_report(report_type, self._filters())

        # Billing officer: allowed billing, opd, ipd; refused lab
        self._report(self.user_billing)._check_report_access('billing')
        self._report(self.user_billing)._check_report_access('opd')
        self._report(self.user_billing)._check_report_access('ipd')
        with self.assertRaises(AccessError):
            self._report(self.user_billing)._check_report_access('lab')
        with self.assertRaises(AccessError):
            self._report(self.user_billing).get_report('lab', self._filters())

        # Receptionist: allowed opd, ipd; refused billing, lab
        self._report(self.user_receptionist)._check_report_access('opd')
        self._report(self.user_receptionist)._check_report_access('ipd')
        with self.assertRaises(AccessError):
            self._report(self.user_receptionist)._check_report_access('billing')
        with self.assertRaises(AccessError):
            self._report(self.user_receptionist)._check_report_access('lab')

        # Doctor: allowed opd, ipd, lab; refused billing
        self._report(self.user_doctor)._check_report_access('opd')
        self._report(self.user_doctor)._check_report_access('ipd')
        self._report(self.user_doctor)._check_report_access('lab')
        with self.assertRaises(AccessError):
            self._report(self.user_doctor)._check_report_access('billing')

        # Nurse: allowed opd, ipd, lab; refused billing
        self._report(self.user_nurse)._check_report_access('opd')
        self._report(self.user_nurse)._check_report_access('ipd')
        self._report(self.user_nurse)._check_report_access('lab')
        with self.assertRaises(AccessError):
            self._report(self.user_nurse)._check_report_access('billing')

        # Lab tech: allowed lab; refused billing, opd, ipd
        self._report(self.user_lab_tech)._check_report_access('lab')
        for report_type in ('billing', 'opd', 'ipd'):
            with self.subTest(report_type=report_type):
                with self.assertRaises(AccessError):
                    self._report(self.user_lab_tech)._check_report_access(report_type)

    def test_doctor_sees_only_assigned_records(self) -> None:
        opd_1 = self._create_opd(doctor_id=self.doctor.id)
        opd_2 = self._create_opd(doctor_id=self.doctor_2.id, patient_id=self.patient_2.id)

        # Doctor 1 running OPD report should see ONLY their own visits
        report = self._report(self.user_doctor).get_report('opd', self._filters())
        doctor_labels = self._labels(report['rows'])
        self.assertIn(self.doctor.name, doctor_labels)
        self.assertNotIn(self.doctor_2.name, doctor_labels)
        self.assertEqual(report['totals']['count'], 1)

        # Manager sees all visits
        mgr_report = self._report(self.user_manager).get_report('opd', self._filters())
        mgr_labels = self._labels(mgr_report['rows'])
        self.assertIn(self.doctor.name, mgr_labels)
        self.assertIn(self.doctor_2.name, mgr_labels)
        self.assertEqual(mgr_report['totals']['count'], 2)

    def test_unknown_report_type_is_refused(self) -> None:
        with self.assertRaises(UserError):
            self._report().get_report('nope', self._filters())


class TestHospitalReportDrilldown(HospitalReportCommon):
    """get_report opens the outermost level; get_drilldown opens the rest."""

    def test_opd_drills_doctor_then_patient_then_visits(self) -> None:
        visit = self._create_opd()
        other = self._create_opd(patient_id=self.patient_2.id)

        report = self._report().get_report('opd', self._filters())
        self.assertEqual(report['res_model'], 'hospital.opd')
        self.assertEqual([column['name'] for column in report['columns']][0], 'label')
        self.assertIn(self.doctor.name, self._labels(report['rows']))
        self.assertEqual(report['totals']['count'], 2)

        # Level 1: the doctor's patients.
        doctor_row = next(r for r in report['rows'] if r['label'] == self.doctor.name)
        self.assertTrue(doctor_row['is_group'])
        self.assertEqual(doctor_row['value'], self.doctor.id)
        self.assertEqual(doctor_row['values']['count'], 2)

        patients = self._report().get_drilldown('opd', self._filters(), [doctor_row['value']])
        self.assertEqual(
            set(self._labels(patients['rows'])), {self.patient.name, self.patient_2.name},
        )

        # Level 2: the visits themselves, no longer groups.
        patient_row = next(r for r in patients['rows'] if r['label'] == self.patient.name)
        records = self._report().get_drilldown(
            'opd', self._filters(), [doctor_row['value'], patient_row['value']],
        )
        self.assertEqual(self._labels(records['rows']), [visit.name])
        row = records['rows'][0]
        self.assertFalse(row['is_group'])
        self.assertEqual(row['id'], visit.id)
        self.assertEqual(row['values']['patient'], self.patient.name)
        self.assertNotIn(other.name, self._labels(records['rows']))

    def test_ipd_drills_ward_then_doctor(self) -> None:
        admission = self._create_ipd()
        report = self._report().get_report('ipd', self._filters())
        ward_row = next(r for r in report['rows'] if r['label'] == self.bed_1.ward_id.name)
        self.assertEqual(ward_row['values']['count'], 1)

        doctors = self._report().get_drilldown('ipd', self._filters(), [ward_row['value']])
        self.assertEqual(self._labels(doctors['rows']), [self.doctor.name])

        records = self._report().get_drilldown(
            'ipd', self._filters(), [ward_row['value'], doctors['rows'][0]['value']],
        )
        self.assertEqual(self._labels(records['rows']), [admission.name])
        self.assertEqual(records['rows'][0]['values']['ward'], self.bed_1.ward_id.name)

    def test_lab_drills_doctor_then_state(self) -> None:
        request = self._create_lab_request(test_types=self.test_cbc | self.test_glucose)
        # The result lines - and so the Tests column - appear with the sample.
        request.action_collect_sample()
        report = self._report().get_report('lab', self._filters())
        doctor_row = next(r for r in report['rows'] if r['label'] == self.doctor.name)

        states = self._report().get_drilldown('lab', self._filters(), [doctor_row['value']])
        self.assertEqual([row['value'] for row in states['rows']], ['sample_collected'])

        records = self._report().get_drilldown(
            'lab', self._filters(), [doctor_row['value'], 'sample_collected'],
        )
        self.assertEqual(self._labels(records['rows']), [request.name])
        self.assertEqual(records['rows'][0]['values']['tests'], 2)
        self.assertEqual(records['rows'][0]['values']['critical'], 0)

    def test_billing_drills_type_then_month(self) -> None:
        invoice = self._create_invoice(lines=[('Surgery', 1.0, 1000.0)])
        invoice.action_post()

        report = self._report().get_report('billing', self._filters())
        self.assertEqual(report['res_model'], 'account.move')
        type_row = report['rows'][0]
        self.assertEqual(type_row['value'], 'opd')
        self.assertAlmostEqual(type_row['values']['amount_total'], 1000.0)

        months = self._report().get_drilldown('billing', self._filters(), [type_row['value']])
        self.assertEqual(len(months['rows']), 1)
        # A period node travels as the ISO first day of the month.
        self.assertEqual(months['rows'][0]['value'], str(self.today.replace(day=1)))

        records = self._report().get_drilldown(
            'billing', self._filters(), [type_row['value'], months['rows'][0]['value']],
        )
        self.assertEqual(self._labels(records['rows']), [invoice.name])
        self.assertAlmostEqual(records['rows'][0]['values']['amount_total'], 1000.0)

    def test_groups_lead_with_the_biggest(self) -> None:
        self._create_opd()
        self._create_opd(patient_id=self.patient_2.id)
        self._create_opd(doctor_id=self.doctor_2.id)
        report = self._report().get_report('opd', self._filters())
        self.assertEqual(
            [row['values']['count'] for row in report['rows']], [2, 1],
        )
        self.assertEqual(report['rows'][0]['label'], self.doctor.name)


class TestHospitalReportFilters(HospitalReportCommon):
    """The filter bar, which replaced the wizard's form."""

    def test_period_excludes_outside_records(self) -> None:
        self._create_opd()
        empty = self._report().get_report('opd', self._filters(
            date_from=self.today.replace(day=1), date_to=self.today.replace(day=1),
        ))
        if self.today.day != 1:
            self.assertEqual(empty['totals']['count'], 0)
        self.assertEqual(self._report().get_report('opd', self._filters())['totals']['count'], 1)

    def test_inverted_period_is_rejected(self) -> None:
        with self.assertRaisesRegex(UserError, "Date From"):
            self._report().get_report('opd', {
                'date_from': self.today, 'date_to': self.today - timedelta(days=1),
            })

    def test_doctor_and_patient_filters(self) -> None:
        mine = self._create_opd()
        self._create_opd(doctor_id=self.doctor_2.id, patient_id=self.patient_2.id)

        by_doctor = self._report().get_report('opd', self._filters(doctor_id=self.doctor.id))
        self.assertEqual(by_doctor['totals']['count'], 1)
        self.assertEqual(self._labels(by_doctor['rows']), [self.doctor.name])

        by_patient = self._report().get_print_data('opd', self._filters(patient=self.patient.name))
        records = [row for row in by_patient['rows'] if not row['is_group']]
        self.assertEqual(self._labels(records), [mine.name])

    def test_ward_filter(self) -> None:
        self._create_ipd()
        other_ward = self.env['hospital.ward'].create({'name': 'HMS Empty Ward', 'code': 'HMSEW'})
        filtered = self._report().get_report('ipd', self._filters(ward_id=other_ward.id))
        self.assertEqual(filtered['totals']['count'], 0)
        self.assertEqual(filtered['rows'], [])


class TestHospitalReportFilterSpecs(HospitalReportCommon):
    """The filter bar is described by the server, one spec per dropdown."""

    def _specs(self, report_type: str) -> dict:
        return {
            spec['name']: spec
            for spec in self.env['hospital.report']._filter_specs(report_type)
        }

    def test_each_report_offers_its_own_filters(self) -> None:
        expected = {
            'billing': ['billing_type', 'invoice_role', 'insurance_company_id', 'billing_state'],
            'opd': ['doctor_id', 'state'],
            'ipd': ['doctor_id', 'ward_id', 'state'],
            'lab': ['doctor_id', 'state', 'test_type_id', 'priority', 'lab_result_status'],
        }
        config = self._report().get_report_config()
        for report_type, names in expected.items():
            with self.subTest(report_type=report_type):
                self.assertEqual(
                    [spec['name'] for spec in config['filters'][report_type]], names,
                )

    def test_every_spec_is_drawable_and_applicable(self) -> None:
        """A spec carries what the bar needs, and its name reaches a domain."""
        for report_type in ('billing', 'opd', 'ipd', 'lab'):
            for spec in self.env['hospital.report']._filter_specs(report_type):
                with self.subTest(report_type=report_type, spec=spec['name']):
                    self.assertTrue(spec['label'])
                    self.assertTrue(spec['placeholder'])
                    self.assertIsInstance(spec['options'], list)
                    for option in spec['options']:
                        self.assertIn('value', option)
                        self.assertTrue(option['label'])
                    # billing_state is the one bucket filter, handled apart.
                    if spec['name'] != 'billing_state':
                        self.assertIn(spec['name'], FILTER_FIELDS[report_type])

    def test_empty_dropdowns_are_left_out(self) -> None:
        """A select holding only its placeholder is not worth a slot."""
        with patch.object(type(self.env['hospital.report']), '_record_options', return_value=[]):
            self.assertNotIn('ward_id', self._specs('ipd'))
        # The selection-backed ones never go away.
        self.assertIn('state', self._specs('ipd'))

    def test_dropdown_values_come_from_the_database(self) -> None:
        doctors = self._specs('opd')['doctor_id']['options']
        self.assertIn(self.doctor.id, [option['value'] for option in doctors])
        self.assertTrue(self._specs('opd')['doctor_id']['numeric'])
        wards = self._specs('ipd')['ward_id']['options']
        self.assertIn(self.ward.id, [option['value'] for option in wards])
        tests = self._specs('lab')['test_type_id']['options']
        self.assertIn(self.test_cbc.id, [option['value'] for option in tests])

    def test_opd_status_filter(self) -> None:
        draft = self._create_opd()
        done = self._create_opd(patient_id=self.patient_2.id)
        done.action_start()
        self.assertEqual(
            [row['label'] for row in self._report().get_tree(
                'opd', self._filters(state='in_progress'))['rows'] if not row['is_group']],
            [done.name],
        )
        self.assertEqual(
            [row['label'] for row in self._report().get_tree(
                'opd', self._filters(state='draft'))['rows'] if not row['is_group']],
            [draft.name],
        )

    def test_ipd_status_filter(self) -> None:
        self._create_ipd()
        self.assertEqual(
            self._report().get_report('ipd', self._filters(state='discharged'))['totals']['count'],
            0,
        )
        self.assertEqual(
            self._report().get_report('ipd', self._filters(state='draft'))['totals']['count'], 1,
        )

    def test_lab_test_type_and_priority_filters(self) -> None:
        cbc = self._create_lab_request(test_types=self.test_cbc)
        self._create_lab_request(test_types=self.test_glucose, priority='2')

        by_test = self._report().get_tree('lab', self._filters(test_type_id=self.test_cbc.id))
        self.assertEqual(
            [row['label'] for row in by_test['rows'] if not row['is_group']], [cbc.name],
        )
        self.assertEqual(
            self._report().get_report('lab', self._filters(priority='2'))['totals']['count'], 1,
        )
        self.assertEqual(
            self._report().get_report('lab', self._filters(priority='0'))['totals']['count'], 1,
        )

    def test_filters_reach_the_printed_header(self) -> None:
        self._create_ipd()
        lines = self._report().get_print_data(
            'ipd', self._filters(ward_id=self.ward.id, state='draft'),
        )['filter_lines']
        self.assertTrue(any(f"Ward: {self.ward.name}" == line for line in lines))
        self.assertTrue(any(line == 'Status: Draft' for line in lines))


class TestHospitalReportTree(HospitalReportCommon):
    """get_tree is what the screen's "Expand all" is built on."""

    def test_tree_returns_every_level_in_display_order(self) -> None:
        visit = self._create_opd()
        other = self._create_opd(doctor_id=self.doctor_2.id, patient_id=self.patient_2.id)
        tree = self._report().get_tree('opd', self._filters())
        self.assertEqual(tree['res_model'], 'hospital.opd')
        self.assertFalse(tree['truncated'])
        self.assertEqual(
            [(row['level'], row['label']) for row in tree['rows']],
            [(0, self.doctor.name), (1, self.patient.name), (2, visit.name),
             (0, self.doctor_2.name), (1, self.patient_2.name), (2, other.name)],
        )

    def test_every_row_carries_the_path_it_sits_at(self) -> None:
        """The screen re-expands a collapsed branch from these paths."""
        self._create_opd()
        tree = self._report().get_tree('opd', self._filters())
        doctor_row, patient_row, record_row = tree['rows']
        self.assertEqual(doctor_row['path'], [self.doctor.id])
        self.assertEqual(patient_row['path'], [self.doctor.id, self.patient.id])
        # A record sits at its parent group's path, not one of its own.
        self.assertEqual(record_row['path'], [self.doctor.id, self.patient.id])
        # And that path really does lead back to the same rows.
        self.assertEqual(
            [row['label'] for row in self._report().get_drilldown(
                'opd', self._filters(), patient_row['path'])['rows']],
            [record_row['label']],
        )

    def test_tree_matches_what_is_printed(self) -> None:
        self._create_opd()
        self._create_lab_request()
        for report_type in ('opd', 'lab'):
            with self.subTest(report_type=report_type):
                tree = self._report().get_tree(report_type, self._filters())
                printed = self._report().get_print_data(report_type, self._filters())
                self.assertEqual(
                    [(row['level'], row['label']) for row in tree['rows']],
                    [(row['level'], row['label']) for row in printed['rows']],
                )

    def test_empty_tree(self) -> None:
        tree = self._report().get_tree('opd', self._filters())
        self.assertEqual(tree['rows'], [])
        self.assertFalse(tree['truncated'])

    def test_unknown_type_and_access(self) -> None:
        with self.assertRaises(UserError):
            self._report().get_tree('nope', self._filters())
        with self.assertRaises(AccessError):
            self._report(self.user_billing).get_tree('lab', self._filters())
        with self.assertRaises(AccessError):
            self._report(self.user_pharmacist).get_tree('opd', self._filters())


class TestHospitalReportPrinting(HospitalReportCommon):
    """What the PDF and the .xlsx export are built from."""

    def test_print_data_expands_every_level(self) -> None:
        visit = self._create_opd()
        data = self._report().get_print_data('opd', self._filters())
        self.assertEqual(data['title'], 'Patient Visit / OPD')
        self.assertFalse(data['truncated'])
        self.assertEqual(
            [(row['level'], row['label']) for row in data['rows']],
            [(0, self.doctor.name), (1, self.patient.name), (2, visit.name)],
        )
        self.assertEqual(data['totals']['count'], 1)
        self.assertEqual([column['name'] for column in data['columns']][-1], 'count')

    def test_print_data_spells_out_the_filters(self) -> None:
        self._create_opd()
        lines = self._report().get_print_data(
            'opd', self._filters(doctor_id=self.doctor.id),
        )['filter_lines']
        self.assertTrue(any('Period' in line for line in lines))
        self.assertTrue(any(self.doctor.name in line for line in lines))

    def test_format_cell(self) -> None:
        report = self._report()
        self.assertEqual(report.format_cell({'type': 'char'}, False), '')
        self.assertEqual(report.format_cell({'type': 'char'}, 'x'), 'x')
        self.assertIn('1', report.format_cell({'type': 'monetary'}, 1000.0))
        self.assertTrue(report.format_cell({'type': 'date'}, self.today))

    def test_print_pdf_action(self) -> None:
        self._create_opd()
        action = self._report().action_print_pdf('opd', self._filters())
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(
            action['report_name'], 'medico_hospital_management.report_summary_document',
        )
        # Only the type and the filters travel; the parser rebuilds the rows.
        self.assertEqual(action['data']['report_type'], 'opd')
        self.assertEqual(action['data']['filters']['date_from'], self.today)

    def test_print_pdf_without_records_is_refused(self) -> None:
        with self.assertRaisesRegex(UserError, "No records match"):
            self._report().action_print_pdf('opd', self._filters())

    def test_export_xlsx_action(self) -> None:
        self._create_opd()
        action = self._report().action_export_xlsx('opd', self._filters(doctor_id=self.doctor.id))
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['target'], 'download')
        parsed = urlparse(action['url'])
        self.assertEqual(parsed.path, '/medico_hospital_management/report/xlsx')
        query = parse_qs(parsed.query)
        self.assertEqual(query['report_type'], ['opd'])
        self.assertEqual(json.loads(query['filters'][0])['doctor_id'], self.doctor.id)

    def test_export_xlsx_without_records_is_refused(self) -> None:
        with self.assertRaisesRegex(UserError, "No records match"):
            self._report().action_export_xlsx('lab', self._filters())
