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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
"""Test suite for all_in_one_sales_kit XLSXReportController."""
import json
from unittest.mock import MagicMock, patch
from odoo.exceptions import AccessError
from odoo.http import Response
from odoo.tests import tagged
from odoo.tests.common import HttpCase
from odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit import XLSXReportController


@tagged('post_install', '-at_install')
class TestAllInOneSalesKitController(HttpCase):
    """Test cases for XLSXReportController."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.controller = XLSXReportController()

    def test_get_report_xlsx_success(self):
        """Test get_report_xlsx generates xlsx response with headers and fileToken cookie."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'doc_ids': [1], 'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertEqual(res, mock_response)
            mock_record.check_access.assert_called_with('read')
            mock_record.get_xlsx_report.assert_called_once_with(
                {'doc_ids': [1], 'report_type': 'Report By Order'}, mock_response)
            mock_response.set_cookie.assert_called_once_with('fileToken', 'dummy-because-api-expects-one')

    def test_get_report_xlsx_with_doc_ids(self):
        """Test get_report_xlsx checks record access when doc_ids are provided."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'doc_ids': [1, 2, 3], 'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertEqual(res, mock_response)
            mock_model.browse.assert_called_with([1, 2, 3])
            mock_record.check_access.assert_called_with('read')
            mock_record.get_xlsx_report.assert_called_once_with(
                {'doc_ids': [1, 2, 3], 'report_type': 'Report By Order'}, mock_response
            )

    def test_get_report_xlsx_with_ids(self):
        """Test get_report_xlsx checks record access when ids are provided."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'ids': [4, 5, 6], 'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertEqual(res, mock_response)
            mock_model.browse.assert_called_with([4, 5, 6])
            mock_record.check_access.assert_called_with('read')
            mock_record.get_xlsx_report.assert_called_once_with(
                {'ids': [4, 5, 6], 'report_type': 'Report By Order'}, mock_response
            )

    def test_get_report_xlsx_with_stringified_recordset_ids(self):
        """Test get_report_xlsx parses stringified recordset identifiers correctly."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'ids': 'sale.report.advance(5,)', 'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sale.report.advance',
                options=options,
                output_format='xlsx',
                report_name='AdvanceReport',
            )
            self.assertEqual(res, mock_response)
            mock_model.browse.assert_called_with([5])
            mock_record.check_access.assert_called_with('read')

    def test_wizard_action_get_excel_report_integration(self):
        """End-to-end test verifying action_get_excel_report output is accepted by get_report_xlsx."""
        partner = self.env['res.partner'].create({'name': 'Test Partner Integration'})
        wizard = self.env['sale.report.advance'].create({
            'type': 'customer',
            'customer_ids': [(4, partner.id)],
        })
        action = wizard.action_get_excel_report()
        self.assertEqual(action.get('type'), 'ir.actions.report')
        self.assertEqual(action.get('report_type'), 'xlsx')

        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id
        mock_request.env = self.env

        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model=action['data']['model'],
                options=action['data']['options'],
                output_format=action['data']['output_format'],
                report_name=action['data']['report_name'],
            )
            self.assertEqual(res, mock_response)
            mock_response.set_cookie.assert_called_once_with('fileToken', 'dummy-because-api-expects-one')

    def test_wizard_action_without_ids_integration(self):
        """End-to-end test verifying controller rejects options lacking any ID."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id
        mock_request.env = self.env

        options_without_ids = json.dumps({
            'start_date': False,
            'end_date': False,
            'partner_id': [],
            'product_id': [],
            'form': [],
            'type': 'customer',
            'no_value': True,
        })
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sale.report.advance',
                options=options_without_ids,
                output_format='xlsx',
                report_name='AdvanceReport',
            )
            mock_response.set_cookie.assert_not_called()

    def test_get_report_xlsx_no_fallback_search_when_no_ids(self):
        """Test get_report_xlsx rejects options lacking ids instead of guessing a record."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.__bool__.return_value = False
        mock_model.search.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            mock_model.search.assert_not_called()
            mock_record.get_xlsx_report.assert_not_called()
            mock_response.set_cookie.assert_not_called()

    def test_get_report_xlsx_access_denied(self):
        """Test get_report_xlsx returns error response when read access is denied."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = True
        mock_record = MagicMock()
        mock_record.check_access.side_effect = AccessError("Access Denied")
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=json.dumps({'doc_ids': [1]}),
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_disallowed_model(self):
        """Test get_report_xlsx rejects unauthorized models."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = True
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        options = json.dumps({})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='res.users',
                options=options,
                output_format='xlsx',
                report_name='UsersReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_model_not_in_env(self):
        """Test get_report_xlsx rejects models not installed/available in request.env."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = False
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        options = json.dumps({})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_unsupported_output_format(self):
        """Test get_report_xlsx rejects non-xlsx output format."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = True
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        options = json.dumps({})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='pdf',
                report_name='SalesReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_unauthorized_user_group(self):
        """Test get_report_xlsx rejects users without sales permissions."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = True
        mock_request.env.user.has_group.return_value = False
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        options = json.dumps({})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_error_handling(self):
        """Test get_report_xlsx catches exceptions and returns error response."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__getitem__.side_effect = Exception("Test Database Exception")
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        options = json.dumps({})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='ErrorReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx_with_order_ids(self):
        """Test get_report_xlsx passes options with order_ids to get_xlsx_report."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({'doc_ids': [1], 'order_ids': [10, 20], 'report_type': 'Report By Order'})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertEqual(res, mock_response)
            mock_model.browse.assert_called_with([1])
            mock_record.check_access.assert_called_with('read')
            mock_record.get_xlsx_report.assert_called_once_with(
                {'doc_ids': [1], 'order_ids': [10, 20], 'report_type': 'Report By Order'}, mock_response
            )

    def test_get_report_xlsx_with_report_lines(self):
        """Test get_report_xlsx passes options with report_lines to get_xlsx_report."""
        mock_request = MagicMock()
        mock_response = MagicMock(spec=Response)
        mock_request.make_response.return_value = mock_response
        mock_request.session.uid = self.env.user.id

        mock_record = MagicMock()
        mock_record.exists.return_value = mock_record
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model
        mock_request.env.__contains__.return_value = True

        options = json.dumps({
            'doc_ids': [1],
            'report_lines': [{'id': 15, 'number': 'SO001'}],
            'report_type': 'Report By Order',
        })
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertEqual(res, mock_response)
            mock_model.browse.assert_called_with([1])
            mock_record.check_access.assert_called_with('read')
            mock_record.get_xlsx_report.assert_called_once_with({
                'doc_ids': [1],
                'report_lines': [{'id': 15, 'number': 'SO001'}],
                'report_type': 'Report By Order',
            }, mock_response)

    def test_get_report_xlsx_nonexistent_records(self):
        """Test get_report_xlsx rejects non-existent doc_ids."""
        mock_request = MagicMock()
        mock_request.session.uid = self.env.user.id
        mock_request.env.__contains__.return_value = True
        mock_request.make_response.side_effect = lambda content, *args, **kwargs: Response(content)

        mock_record = MagicMock()
        mock_record.exists.return_value = False
        mock_model = MagicMock()
        mock_model.browse.return_value = mock_record
        mock_request.env.__getitem__.return_value = mock_model

        options = json.dumps({'doc_ids': [9999]})
        with patch('odoo.addons.all_in_one_sales_kit.controllers.all_in_one_sales_kit.request', mock_request):
            res = self.controller.get_report_xlsx(
                model='sales.report',
                options=options,
                output_format='xlsx',
                report_name='SalesReport',
            )
            self.assertIn('Odoo Server Error', res.get_data(as_text=True))

    def test_get_report_xlsx(self):
        """Direct test case for get_report_xlsx."""
        return self.test_get_report_xlsx_success()
