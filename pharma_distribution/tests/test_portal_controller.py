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
"""Tests for pharma_distribution portal HTTP controller routes."""
import base64
from datetime import timedelta
from io import BytesIO

from odoo import fields
from odoo.tests.common import HttpCase

GIF_BYTES = base64.b64decode(b'R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7')


class TestPortalController(HttpCase):
    """Test suite for portal registration and document download routes."""

    def test_portal_registration_token_access(self):
        """Verify portal registration route rejects invalid tokens and renders for valid tokens."""
        cust = self.env['customer'].create({
            'name': 'Portal Test Pharmacy',
            'customer_type': 'pharmacy',
            'email': 'portal@pharmacy.example',
        })
        cust.action_send_request()

        bad_resp = self.url_open(f'/pharma/customer/registration/{cust.id}?access_token=invalid_token')
        self.assertEqual(bad_resp.status_code, 200)
        self.assertIn(b'403', bad_resp.content)

        good_resp = self.url_open(f'/pharma/customer/registration/{cust.id}?access_token={cust.access_token}')
        self.assertEqual(good_resp.status_code, 200)
        self.assertIn(b'Portal Test Pharmacy', good_resp.content)
        self.assertIn(b'Retail Drug License No. (Form 20/21)', good_resp.content)
        self.assertIn(b'name="pharmacy_license_no"', good_resp.content)
        self.assertIn(b'name="pharmacy_license_file"', good_resp.content)
        self.assertIn(b'Business Registration Certificate', good_resp.content)
        self.assertIn(b'Optional / Tax IDs', good_resp.content)
        self.assertNotIn(b'pharma-hero-type-pill', good_resp.content)
        self.assertNotIn(b'Facility Information', good_resp.content)
        self.assertNotIn(b'Mandatory Licenses', good_resp.content)
        self.assertNotIn(b'Pharmacist Council Registration', good_resp.content)
        self.assertNotIn(b'QA Questionnaire', good_resp.content)
        self.assertNotIn(b'Please verify all license numbers, expiry dates, and attached documents are accurate before submitting.', good_resp.content)

    def test_portal_manufacturer_gmp_certificate(self):
        """A manufacturer's license and GMP certificate numbers are saved from the portal form."""
        cust = self.env['customer'].create({
            'name': 'Portal Test Manufacturer',
            'customer_type': 'manufacturer',
            'email': 'portal@manufacturer.example',
        })
        cust.action_send_request()
        future_str = (fields.Date.today() + timedelta(days=180)).strftime('%Y-%m-%d')
        payload = {
            'access_token': cust.access_token,
            'mfg_license_no': 'MFG-1122',
            'mfg_license_expiry': future_str,
            'gmp_cert_no': 'GMP-3344',
            'gmp_cert_expiry': future_str,
        }
        files = {
            'mfg_license_file': ('mfg.gif', BytesIO(GIF_BYTES), 'image/gif'),
            'gmp_certificate_file': ('gmp.gif', BytesIO(GIF_BYTES), 'image/gif'),
        }
        for criterion in cust._get_portal_required_criteria():
            payload[f'criterion_expiry_{criterion.id}'] = future_str
            files[f'criterion_file_{criterion.id}'] = ('doc.gif', BytesIO(GIF_BYTES), 'image/gif')
        response = self.opener.post(
            f'{self.base_url()}/pharma/customer/registration/{cust.id}/submit',
            data=payload, files=files)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Documents Successfully Submitted!', response.content)
        self.assertEqual(cust.state, 'documents_received')
        self.assertEqual((cust.mfg_license_no, cust.gmp_cert_no), ('MFG-1122', 'GMP-3344'))
