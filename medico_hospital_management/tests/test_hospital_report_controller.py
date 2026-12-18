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

import io
import json
import threading
import unittest
import zipfile
from urllib.parse import urlencode

from odoo import fields
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import HospitalTestMixin

XLSX_MIMETYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@tagged('post_install', '-at_install')
class TestHospitalReportXlsxController(HospitalTestMixin, HttpCase):
    """/medico_hospital_management/report/xlsx streams one drill-down as a spreadsheet."""

    http_request_key: str = ''
    http_request_allow_all: bool = False

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        httpd_alive = any(
            t.name == 'odoo.service.httpd' and t.is_alive()
            for t in threading.enumerate()
        )
        if not httpd_alive:
            raise unittest.SkipTest(
                f"HTTP test server thread 'odoo.service.httpd' is not running "
                f"(port {cls.http_port()} is already in use by another process)."
            )
        cls.env = cls.env(context=dict(cls.env.context, mail_create_nolog=True, mail_notrack=True))
        cls._setup_hospital_fixtures()
        cls.today = fields.Date.from_string('2040-01-15')
        cls.opd = cls.env['hospital.opd'].create({
            'patient_id': cls.patient.id, 'doctor_id': cls.doctor.id, 'date': cls.today,
        })
        cls.lab_req = cls.env['hospital.lab.request'].create({
            'patient_id': cls.patient.id, 'doctor_id': cls.doctor.id, 'date': cls.today,
            'test_type_ids': [cls.test_cbc.id],
        })

    def _url(self, report_type: str = 'opd', **filters) -> str:
        values = {'date_from': str(self.today), 'date_to': str(self.today)}
        values.update(filters)
        query = urlencode({'report_type': report_type, 'filters': json.dumps(values)})
        return f'/medico_hospital_management/report/xlsx?{query}'

    def test_manager_downloads_xlsx(self) -> None:
        self.authenticate('hms_manager', 'hms_manager')
        response = self.url_open(self._url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], XLSX_MIMETYPE)
        self.assertIn('hospital_opd_report.xlsx', response.headers['Content-Disposition'])
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertIn('xl/workbook.xml', archive.namelist())
            shared = archive.read('xl/sharedStrings.xml').decode()
        self.assertIn('Patient Visit / OPD Report', shared)
        # The drill-down, every level of it, down to the visit.
        self.assertIn(self.doctor.name, shared)
        self.assertIn(self.patient.name, shared)
        self.assertIn(self.opd.name, shared)
        self.assertIn('Total', shared)

    def test_filters_narrow_the_download(self) -> None:
        self.authenticate('hms_manager', 'hms_manager')
        response = self.url_open(self._url(doctor_id=self.doctor_2.id))
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            shared = archive.read('xl/sharedStrings.xml').decode()
        self.assertNotIn(self.opd.name, shared)

    def test_billing_officer_report_xlsx(self) -> None:
        self.authenticate('hms_billing', 'hms_billing')
        # Allowed on OPD
        response = self.url_open(self._url('opd'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], XLSX_MIMETYPE)
        # Denied on Lab
        with mute_logger('odoo.http'):
            response = self.url_open(self._url('lab'))
        self.assertEqual(response.status_code, 403)
        self.assertNotEqual(response.headers.get('Content-Type'), XLSX_MIMETYPE)

    def test_lab_technician_report_xlsx(self) -> None:
        self.authenticate('hms_lab_tech', 'hms_lab_tech')
        # Allowed on Lab
        response = self.url_open(self._url('lab'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], XLSX_MIMETYPE)
        # Denied on OPD
        with mute_logger('odoo.http'):
            response = self.url_open(self._url('opd'))
        self.assertEqual(response.status_code, 403)
        self.assertNotEqual(response.headers.get('Content-Type'), XLSX_MIMETYPE)

    def test_pharmacist_denied_all_reports(self) -> None:
        self.authenticate('hms_pharmacist', 'hms_pharmacist')
        with mute_logger('odoo.http'):
            response = self.url_open(self._url('opd'))
        self.assertEqual(response.status_code, 403)

    def test_unknown_report_type_is_404(self) -> None:
        self.authenticate('hms_manager', 'hms_manager')
        with mute_logger('odoo.http'):
            response = self.url_open(self._url('nope'))
        self.assertEqual(response.status_code, 404)

    def test_malformed_filters_is_404(self) -> None:
        self.authenticate('hms_manager', 'hms_manager')
        url = '/medico_hospital_management/report/xlsx?' + urlencode({
            'report_type': 'opd', 'filters': 'not-json',
        })
        with mute_logger('odoo.http'):
            response = self.url_open(url)
        self.assertEqual(response.status_code, 404)

    def test_anonymous_is_redirected_to_login(self) -> None:
        response = self.url_open(self._url(), allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertIn('/web/login', response.headers['Location'])
