# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Harshitha AP (Contact : odoo@cybrosys.com)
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
from unittest.mock import Mock, patch

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestUPCItemDBIntegration(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        cls.product_template = cls.env['product.template']

    def _mock_api_response(self):
        response = Mock()
        response.json.return_value = {
            'code': 'OK',
            'items': [{
                'title': 'Demo Product',
                'description': 'Demo Description',
                'highest_recorded_price': 100.0,
                'model': 'MODEL001',
                'category': 'Electronics>Mobile',
                'weight': '2 kg',
                'images': [],
            }]
        }
        return response

    # ---------------------------------------------------------
    # Valid UPC
    # ---------------------------------------------------------

    @patch('odoo.addons.upcitemdb_integration.models.product_template.requests.get')
    def test_valid_upc_populates_product(self, mock_get):
        mock_get.return_value = self._mock_api_response()

        product = self.product_template.new({
            'barcode': '123456789012'
        })

        product._onchange_barcode()

        self.assertEqual(product.name, 'Demo Product')
        self.assertEqual(product.description_sale, 'Demo Description')
        self.assertEqual(product.list_price, 100.0)
        self.assertEqual(product.default_code, 'MODEL001')

    # ---------------------------------------------------------
    # Duplicate Barcode
    # ---------------------------------------------------------

    def test_duplicate_barcode_validation(self):
        self.product_template.create({
            'name': 'Existing Product',
            'barcode': '123456789012',
        })

        product = self.product_template.new({
            'barcode': '123456789012'
        })

        with self.assertRaises(UserError):
            product._onchange_barcode()

    # ---------------------------------------------------------
    # Invalid UPC
    # ---------------------------------------------------------

    @patch('odoo.addons.upcitemdb_integration.models.product_template.requests.get')
    def test_invalid_upc_validation(self, mock_get):
        response = Mock()
        response.json.return_value = {
            'code': 'INVALID_UPC'
        }
        mock_get.return_value = response

        product = self.product_template.new({
            'barcode': '123456789012'
        })

        with self.assertRaises(UserError):
            product._onchange_barcode()

    # ---------------------------------------------------------
    # Category Creation
    # ---------------------------------------------------------

    @patch('odoo.addons.upcitemdb_integration.models.product_template.requests.get')
    def test_category_creation(self, mock_get):
        mock_get.return_value = self._mock_api_response()

        product = self.product_template.new({
            'barcode': '123456789012'
        })

        product._onchange_barcode()

        self.assertTrue(product.categ_id)
        self.assertEqual(product.categ_id.name, 'Mobile')
        self.assertEqual(product.categ_id.parent_id.name, 'Electronics')

    # ---------------------------------------------------------
    # Weight Conversion
    # ---------------------------------------------------------

    @patch('odoo.addons.upcitemdb_integration.models.product_template.requests.get')
    def test_weight_conversion(self, mock_get):
        mock_get.return_value = self._mock_api_response()

        product = self.product_template.new({
            'barcode': '123456789012'
        })

        product._onchange_barcode()

        self.assertEqual(product.weight, 2.0)
