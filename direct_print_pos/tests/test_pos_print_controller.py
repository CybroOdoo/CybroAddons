# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################
from odoo.tests.common import TransactionCase, tagged
from odoo.addons.direct_print_pos.controllers.pos_print_controller import DirectPrintPOSController
from unittest.mock import patch, MagicMock, call
import base64


@tagged('post_install', '-at_install')
class TestPosPrintController(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.controller = DirectPrintPOSController()

    def _setup_mocks(self):
        """Helper to create and return standard mocks for controller tests."""
        mock_request = MagicMock()
        mock_env = MagicMock()
        mock_request.env = mock_env
        mock_gateway_class = MagicMock()

        # POS template enabled
        mock_env['ir.config_parameter'].sudo().get_param.return_value = 'True'

        # Default order
        mock_order = MagicMock()
        mock_order.exists.return_value = True
        mock_order.id = 1
        mock_env['pos.order'].browse.return_value = mock_order

        # Default template and report
        mock_report = MagicMock()
        mock_template = MagicMock()
        mock_template.report_id = mock_report
        mock_env['pos.print.template'].search.return_value = mock_template
        mock_env['ir.actions.report']._render_qweb_pdf.return_value = (b'PDF_DATA', 'pdf')

        # Default company and single printer
        mock_company = MagicMock()
        mock_env.company = mock_company
        mock_company.api_key_print_node = 'TEST_API_KEY'
        mock_company.multiple_printers = False
        mock_printer = MagicMock()
        mock_printer.id_of_printer = 123
        mock_company.available_printers_id = mock_printer

        return mock_request, mock_env, mock_gateway_class, mock_order, mock_template, mock_report, mock_company

    def test_print_receipt_custom_settings_disabled(self):
        """Test print_receipt_custom when POS templates are disabled in settings."""
        mock_request, mock_env, mock_gateway_class, *_ = self._setup_mocks()
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            for val in ['False', False, None]:
                mock_env['ir.config_parameter'].sudo().get_param.return_value = val
                res = self.controller.print_receipt_custom(order_id=1)
                self.assertFalse(res.get('success'))
                self.assertEqual(res.get('error'), "Please enable POS template in the settings.")

    def test_print_receipt_custom_missing_order_id(self):
        """Test print_receipt_custom when order_id is missing, None, or 0."""
        mock_request, mock_env, mock_gateway_class, *_ = self._setup_mocks()
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            for invalid_order_id in (None, 0):
                res = self.controller.print_receipt_custom(order_id=invalid_order_id)
                self.assertEqual(res.get('error'), "Order ID is required")

    def test_print_receipt_custom_order_not_found(self):
        """Test print_receipt_custom when order cannot be found in database."""
        mock_request, mock_env, mock_gateway_class, mock_order, *_ = self._setup_mocks()
        mock_order.exists.return_value = False
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=999)
            self.assertEqual(res.get('error'), "Order with ID 999 not found")

    def test_print_receipt_custom_uses_default_template(self):
        """Test print_receipt_custom resolves the default template (is_default=True) and its report."""
        mock_request, mock_env, mock_gateway_class, mock_order, mock_template, mock_report, _ = self._setup_mocks()
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_env['pos.print.template'].search.assert_called_with([('is_default', '=', True)], limit=1)
            mock_env['ir.actions.report']._render_qweb_pdf.assert_called_once_with(mock_report, [mock_order.id])

    def test_print_receipt_custom_fallback_first_template(self):
        """Test print_receipt_custom falls back to first template when no default is set."""
        mock_request, mock_env, mock_gateway_class, mock_order, mock_template, mock_report, _ = self._setup_mocks()
        mock_env['pos.print.template'].search.side_effect = lambda domain, **kwargs: False if domain == [('is_default', '=', True)] else mock_template
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_env['ir.actions.report']._render_qweb_pdf.assert_called_once_with(mock_report, [mock_order.id])

    def test_print_receipt_custom_fallback_default_report_action(self):
        """Test print_receipt_custom falls back to default action report if no template or report_id exists."""
        mock_request, mock_env, mock_gateway_class, mock_order, *_ = self._setup_mocks()
        mock_env['pos.print.template'].search.return_value = False
        mock_default_report = MagicMock()
        mock_env.ref.return_value = mock_default_report
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_env.ref.assert_called_with('direct_print_pos.action_report_pos_receipt_direct_print', raise_if_not_found=False)
            mock_env['ir.actions.report']._render_qweb_pdf.assert_called_once_with(mock_default_report, [mock_order.id])

    def test_print_receipt_custom_template_without_report_fallback(self):
        """Test print_receipt_custom falls back to default report action when template has no report_id."""
        mock_request, mock_env, mock_gateway_class, mock_order, mock_template, *_ = self._setup_mocks()
        mock_template.report_id = False
        mock_default_report = MagicMock()
        mock_env.ref.return_value = mock_default_report
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_env.ref.assert_called_with('direct_print_pos.action_report_pos_receipt_direct_print', raise_if_not_found=False)
            mock_env['ir.actions.report']._render_qweb_pdf.assert_called_once_with(mock_default_report, [mock_order.id])

    def test_print_receipt_custom_no_report_configured(self):
        """Test print_receipt_custom returns error if neither template report nor default report exists."""
        mock_request, mock_env, mock_gateway_class, *_ = self._setup_mocks()
        mock_env['pos.print.template'].search.return_value = False
        mock_env.ref.return_value = False
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertFalse(res.get('success'))
            self.assertEqual(res.get('error'), "No POS receipt report configured.")

    def test_print_receipt_custom_single_printer_success(self):
        """Test successful print execution with single printer configuration."""
        mock_request, mock_env, mock_gateway_class, mock_order, _, _, mock_company = self._setup_mocks()
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_gateway_class.assert_called_once_with(url='https://api.printnode.com/', apikey='TEST_API_KEY')
            mock_gateway_class.return_value.PrintJob.assert_called_once_with(
                printer=123,
                options={"copies": 1},
                base64=base64.b64encode(b'PDF_DATA').decode('utf-8')
            )

    def test_print_receipt_custom_single_printer_missing(self):
        """Test print_receipt_custom returns error when single printer is not configured."""
        mock_request, mock_env, mock_gateway_class, _, _, _, mock_company = self._setup_mocks()
        mock_company.available_printers_id = False
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertFalse(res.get('success'))
            self.assertEqual(res.get('error'), "Please select a printer.")

    def test_print_receipt_custom_multiple_printers_success(self):
        """Test successful print execution when multiple printers are configured."""
        mock_request, mock_env, mock_gateway_class, _, _, _, mock_company = self._setup_mocks()
        mock_company.multiple_printers = True
        mock_printer1 = MagicMock()
        mock_printer1.id_of_printer = 101
        mock_printer2 = MagicMock()
        mock_printer2.id_of_printer = 102
        mock_company.printers_ids = [mock_printer1, mock_printer2]
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertTrue(res.get('success'))
            mock_gateway_class.assert_called_once_with(url='https://api.printnode.com/', apikey='TEST_API_KEY')
            encoded = base64.b64encode(b'PDF_DATA').decode('utf-8')
            mock_gateway_class.return_value.PrintJob.assert_has_calls([
                call(printer=101, options={"copies": 1}, base64=encoded),
                call(printer=102, options={"copies": 1}, base64=encoded),
            ])
            self.assertEqual(mock_gateway_class.return_value.PrintJob.call_count, 2)

    def test_print_receipt_custom_multiple_printers_empty(self):
        """Test print_receipt_custom returns error when multiple printers are enabled but none configured."""
        mock_request, mock_env, mock_gateway_class, _, _, _, mock_company = self._setup_mocks()
        mock_company.multiple_printers = True
        mock_company.printers_ids = []
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class):
            res = self.controller.print_receipt_custom(order_id=1)
            self.assertFalse(res.get('success'))
            self.assertEqual(res.get('error'), "Please select at least one printer.")

    def _setup_real_env_pos_user(self):
        """Prepare real ORM records and a non-sudo POS user environment for controller tests."""
        self.env['ir.config_parameter'].sudo().set_param('direct_print_pos.enable_pos_templates', 'True')
        self.env['pos.print.template'].search([]).unlink()

        printer = self.env['printer.details'].create({
            'id_of_printer': '456',
            'printers_name': 'POS Test Printer',
        })
        self.env.company.write({
            'api_key_print_node': 'REAL_ENV_KEY',
            'multiple_printers': False,
            'available_printers_id': printer.id,
        })
        pos_user = self.env['res.users'].create({
            'name': 'POS Print Controller User',
            'login': 'pos_print_controller_user',
            'email': 'pos_print_controller@test.com',
            'groups_id': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('point_of_sale.group_pos_user').id,
            ])],
        })
        return self.env(user=pos_user), printer

    def test_print_receipt_custom_real_env_pos_user_uses_default_template(self):
        """Test print_receipt_custom with real ORM and POS user (no sudo) resolves default template."""
        pos_env, _ = self._setup_real_env_pos_user()
        custom_report = self.env['ir.actions.report'].create({
            'name': 'Custom Default POS Report',
            'model': 'pos.order',
            'report_type': 'qweb-pdf',
            'report_name': 'direct_print_pos.custom_pos_receipt_default',
        })
        other_report = self.env['ir.actions.report'].create({
            'name': 'Non Default POS Report',
            'model': 'pos.order',
            'report_type': 'qweb-pdf',
            'report_name': 'direct_print_pos.custom_pos_receipt_other',
        })
        self.env['pos.print.template'].create({
            'name': 'Non Default Template',
            'report_id': other_report.id,
            'is_default': False,
        })
        self.env['pos.print.template'].create({
            'name': 'Default Template',
            'report_id': custom_report.id,
            'is_default': True,
        })

        mock_request = MagicMock()
        mock_request.env = pos_env
        mock_gateway_class = MagicMock()
        PosOrderModel = type(self.env['pos.order'])
        ReportModel = type(self.env['ir.actions.report'])

        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class), \
             patch.object(PosOrderModel, 'exists', autospec=True, side_effect=lambda rec: rec), \
             patch.object(ReportModel, '_render_qweb_pdf', autospec=True, return_value=(b'REAL_PDF', 'pdf')) as mock_render:
            res = self.controller.print_receipt_custom(order_id=1)

        self.assertTrue(res.get('success'))
        self.assertEqual(mock_render.call_count, 1)
        self.assertEqual(mock_render.call_args.args[1], custom_report)
        self.assertEqual(mock_render.call_args.args[2], [1])
        mock_gateway_class.return_value.PrintJob.assert_called_once_with(
            printer=456,
            options={"copies": 1},
            base64=base64.b64encode(b'REAL_PDF').decode('utf-8'),
        )

    def test_print_receipt_custom_real_env_fallback_first_and_default_report(self):
        """Test print_receipt_custom real ORM fallback from first template to default report action."""
        pos_env, _ = self._setup_real_env_pos_user()
        first_report = self.env['ir.actions.report'].create({
            'name': 'First POS Report',
            'model': 'pos.order',
            'report_type': 'qweb-pdf',
            'report_name': 'direct_print_pos.custom_pos_receipt_first',
        })
        first_tpl = self.env['pos.print.template'].create({
            'name': 'First Non-Default Template',
            'report_id': first_report.id,
            'is_default': False,
        })

        mock_request = MagicMock()
        mock_request.env = pos_env
        mock_gateway_class = MagicMock()
        PosOrderModel = type(self.env['pos.order'])
        ReportModel = type(self.env['ir.actions.report'])

        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class), \
             patch.object(PosOrderModel, 'exists', autospec=True, side_effect=lambda rec: rec), \
             patch.object(ReportModel, '_render_qweb_pdf', autospec=True, return_value=(b'FIRST_PDF', 'pdf')) as mock_render:
            res = self.controller.print_receipt_custom(order_id=1)
        self.assertTrue(res.get('success'))
        self.assertEqual(mock_render.call_args.args[1], first_report)

        # Clear template report_id -> falls back to direct_print_pos.action_report_pos_receipt_direct_print
        first_tpl.report_id = False
        default_report = self.env.ref('direct_print_pos.action_report_pos_receipt_direct_print')
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request), \
             patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.Gateway', mock_gateway_class), \
             patch.object(PosOrderModel, 'exists', autospec=True, side_effect=lambda rec: rec), \
             patch.object(ReportModel, '_render_qweb_pdf', autospec=True, return_value=(b'FALLBACK_PDF', 'pdf')) as mock_render:
            res = self.controller.print_receipt_custom(order_id=1)
        self.assertTrue(res.get('success'))
        self.assertEqual(mock_render.call_args.args[1], default_report)

    def test_print_receipt_custom_real_env_order_not_found(self):
        """Test print_receipt_custom returns error for a non-existent pos.order in real ORM."""
        pos_env, _ = self._setup_real_env_pos_user()
        mock_request = MagicMock()
        mock_request.env = pos_env
        with patch('odoo.addons.direct_print_pos.controllers.pos_print_controller.request', mock_request):
            res = self.controller.print_receipt_custom(order_id=999999999)
        self.assertEqual(res.get('error'), "Order with ID 999999999 not found")
