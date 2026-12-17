# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.info)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
from unittest.mock import MagicMock, patch

from odoo.exceptions import AccessError
from odoo.tests.common import HttpCase, TransactionCase, tagged

from odoo.addons.auto_fill.controllers.auto_fill import AutoFill


@tagged("post_install", "-at_install")
class TestAutoFillController(TransactionCase):
    def setUp(self):
        super().setUp()
        self.controller = AutoFill()
        # Create a test partner to ensure we have data
        self.partner = self.env["res.partner"].create(
            {
                "name": "AutoFillTestingPartnerNameXYZ",
            },
        )
        self.env.flush_all()

    def test_get_matching_records_empty_value(self):
        """Test with empty search value, should return empty list"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res = self.controller.get_matching_records(
                model="res.partner",
                field="name",
                value="",
            )
            self.assertEqual(res, [])

    def test_get_matching_records_with_matches(self):
        """Test with valid search value that matches our partner"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res = self.controller.get_matching_records(
                model="res.partner",
                field="name",
                value="AutoFillTestingPartnerName",
            )
            self.assertTrue(len(res) > 0, "Should return at least one record")
            names = [r[0] for r in res]
            self.assertIn("AutoFillTestingPartnerNameXYZ", names)

    def test_get_matching_records_no_matches(self):
        """Test with valid search value that does not match any record"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res = self.controller.get_matching_records(
                model="res.partner",
                field="name",
                value="NonExistentPartnerNameXYZabc",
            )
            names = [r[0] for r in res]
            self.assertNotIn("AutoFillTestingPartnerNameXYZ", names)

    def test_get_matching_records_non_char_field(self):
        """Test that non-char fields (e.g. text or integer) are rejected"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res = self.controller.get_matching_records(
                model="res.partner",
                field="comment",
                value="test",
            )
            self.assertEqual(res, [])
            res_id = self.controller.get_matching_records(
                model="res.partner",
                field="id",
                value="1",
            )
            self.assertEqual(res_id, [])

    def test_get_matching_records_field_access_denied(self):
        """Test that field-level access restriction returns empty list"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            with patch.object(
                type(self.env["res.partner"]),
                "has_field_access",
                return_value=False,
            ):
                res = self.controller.get_matching_records(
                    model="res.partner",
                    field="name",
                    value="AutoFillTestingPartnerName",
                )
                self.assertEqual(res, [])

    def test_get_matching_records_model_access_denied(self):
        """Test that model-level read access restriction returns empty list"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            with patch.object(
                type(self.env["res.partner"]),
                "has_access",
                return_value=False,
            ):
                res = self.controller.get_matching_records(
                    model="res.partner",
                    field="name",
                    value="AutoFillTestingPartnerName",
                )
                self.assertEqual(res, [])

    def test_get_matching_records_invalid_model_or_field(self):
        """Test with invalid model or field name"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res1 = self.controller.get_matching_records(
                model="non.existent.model",
                field="name",
                value="test",
            )
            self.assertEqual(res1, [])
            res2 = self.controller.get_matching_records(
                model="res.partner",
                field="non_existent_field",
                value="test",
            )
            self.assertEqual(res2, [])

    def test_get_matching_records_invalid_env(self):
        """Test that invalid request.env returns empty list without falling back to SUPERUSER_ID"""
        mock_request = MagicMock()
        mock_request.env = None
        mock_request.cr = self.env.cr
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            res = self.controller.get_matching_records(
                model="res.partner",
                field="name",
                value="AutoFillTestingPartnerName",
            )
            self.assertEqual(res, [])

    def test_get_matching_records_read_group_access_error(self):
        """Test that AccessError during read_group is handled gracefully and returns empty list"""
        mock_request = MagicMock()
        mock_request.env = self.env
        with patch("odoo.addons.auto_fill.controllers.auto_fill.request", mock_request):
            with patch.object(
                type(self.env["res.partner"]),
                "read_group",
                side_effect=AccessError("Access Denied"),
            ):
                res = self.controller.get_matching_records(
                    model="res.partner",
                    field="name",
                    value="AutoFillTestingPartnerName",
                )
                self.assertEqual(res, [])


@tagged("post_install", "-at_install")
class TestAutoFillHttp(HttpCase):
    def setUp(self):
        super().setUp()
        self.partner = self.env["res.partner"].create(
            {
                "name": "AutoFillHttpPartnerXYZ",
            },
        )

    def test_matching_records_endpoint(self):
        """Test the actual HTTP jsonrpc endpoint /matching/records"""
        self.authenticate("admin", "admin")
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {
                "model": "res.partner",
                "field": "name",
                "value": "AutoFillHttpPartner",
            },
        }

        response = self.url_open(
            "/matching/records",
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 200)

        res_json = response.json()
        self.assertIn("result", res_json, "Response should contain 'result' key")

        result_data = res_json["result"]
        names = [r[0] for r in result_data]
        self.assertIn(
            "AutoFillHttpPartnerXYZ",
            names,
            "Should find the created partner",
        )
