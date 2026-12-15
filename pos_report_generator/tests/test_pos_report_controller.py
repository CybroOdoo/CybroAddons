# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav P P  (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
################################################################################
import json

from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestPosReportController(HttpCase):
    """Test the XLSX download route."""

    def _post(self, output_format):
        self.authenticate('admin', 'admin')
        return self.url_open('/pos_dynamic_xlsx_reports', data={
            'model': 'pos.report',
            'options': json.dumps({
                'report_type': 'report_by_salesman',
                'report_type_name': 'Report by Salesperson',
            }),
            'output_format': output_format,
            'report_data': json.dumps([
                {'name': 'Mitchell Admin', 'order': 1, 'qty': 2.0,
                 'amount': 300.0},
            ]),
            'report_name': 'PoS Report',
        })

    def test_download_xlsx(self):
        """The route streams an XLSX file."""
        response = self._post('xlsx')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'],
                         'application/vnd.ms-excel')
        self.assertIn('.xlsx', response.headers['Content-Disposition'])
        self.assertEqual(response.cookies.get('fileToken'),
                         'dummy-because-api-expects-one')
        self.assertTrue(response.content.startswith(b'PK'))

    def test_unsupported_format(self):
        """An unsupported format returns the serialized error."""
        response = self._post('pdf')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Odoo Server Error', response.text)
