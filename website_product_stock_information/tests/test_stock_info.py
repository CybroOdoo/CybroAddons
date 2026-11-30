# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from unittest.mock import MagicMock, patch

from odoo.tests import common, tagged

from ..controllers.website_sale import WebsiteSaleStockInfo


@tagged('post_install', '-at_install')
class TestWebsiteProductStockInfo(common.TransactionCase):

    def setUp(self):
        super().setUp()
        self.Location = self.env['stock.location']
        self.Product = self.env['product.template']
        self.StockQuant = self.env['stock.quant']

        # Create a specific location
        self.warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id)
        ], limit=1)
        self.specific_location = self.Location.create({
            'name': 'Specific Location',
            'location_id': self.warehouse.lot_stock_id.id,
            'usage': 'internal',
        })
        self.child_location = self.Location.create({
            'name': 'Child Location',
            'location_id': self.specific_location.id,
            'usage': 'internal',
        })
        self.other_location = self.Location.create({
            'name': 'Other Location',
            'location_id': self.warehouse.lot_stock_id.id,
            'usage': 'internal',
        })

        # Create a product
        self.product_tmpl = self.Product.create({
            'name': 'Test Stock Product',
            'is_storable': True,
            'location_type': 'specific',
            'stock_location_id': self.specific_location.id,
            'stock_type': 'on_hand',
        })

    def test_stock_calculation_on_hand(self):
        """Test on-hand stock calculation for specific, child, and all locations."""
        product = self.product_tmpl.product_variant_id

        # Initial stock should be 0
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 0)
        self.assertEqual(combination_info['stock'], 'out_of_stock')

        # Add stock to the specific location
        self.StockQuant.with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': self.specific_location.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()

        # Check stock again
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 10)
        self.assertEqual(combination_info['stock'], 'in_stock')

        # Add stock to child location under specific location
        self.StockQuant.with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': self.child_location.id,
            'inventory_quantity': 5,
        }).action_apply_inventory()

        # Child location stock must be included in specific location
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 15)
        self.assertEqual(combination_info['stock'], 'in_stock')

        # Add stock to another location outside specific location
        self.StockQuant.with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': self.other_location.id,
            'inventory_quantity': 7,
        }).action_apply_inventory()

        # The count for 'specific' location should still be 15
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 15)

        # Switch to 'all' locations
        self.product_tmpl.location_type = 'all'
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 22)

    def test_stock_calculation_forecast_mode(self):
        """Test forecasted stock calculation including exclusion of cancelled moves."""
        product = self.product_tmpl.product_variant_id
        customer_loc = self.env.ref('stock.stock_location_customers')
        supplier_loc = self.env.ref('stock.stock_location_suppliers')

        # Initial inventory of 10 in specific location
        self.StockQuant.with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': self.specific_location.id,
            'inventory_quantity': 10,
        }).action_apply_inventory()

        self.product_tmpl.stock_type = 'forecast'
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 10)
        self.assertEqual(combination_info['stock'], 'in_stock')

        # Create incoming move (supplier -> specific location)
        move_in = self.env['stock.move'].create({
            'name': 'Test Incoming Move',
            'product_id': product.id,
            'product_uom_qty': 5,
            'product_uom': product.uom_id.id,
            'location_id': supplier_loc.id,
            'location_dest_id': self.specific_location.id,
        })
        move_in._action_confirm()

        # Forecasted stock increases by 5
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 15)

        # Create outgoing move (specific location -> customer)
        move_out = self.env['stock.move'].create({
            'name': 'Test Outgoing Move',
            'product_id': product.id,
            'product_uom_qty': 4,
            'product_uom': product.uom_id.id,
            'location_id': self.specific_location.id,
            'location_dest_id': customer_loc.id,
        })
        move_out._action_confirm()

        # Forecasted stock decreases by 4
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 11)

        # Cancelled move must NOT affect forecasted stock
        move_cancelled = self.env['stock.move'].create({
            'name': 'Test Cancelled Move',
            'product_id': product.id,
            'product_uom_qty': 6,
            'product_uom': product.uom_id.id,
            'location_id': self.specific_location.id,
            'location_dest_id': customer_loc.id,
        })
        move_cancelled._action_confirm()
        move_cancelled._action_cancel()

        # Forecasted stock should remain 11
        combination_info = self.product_tmpl._get_combination_info()
        self.assertEqual(combination_info['free_qty'], 11)
        self.assertEqual(combination_info['stock'], 'in_stock')

    def test_res_config_settings_defaults(self):
        """Test saving and retrieving default settings and their effect on new products."""
        settings = self.env['res.config.settings'].create({
            'location_type': 'specific',
            'stock_location_id': self.specific_location.id,
            'stock_type': 'forecast',
        })
        settings.set_values()
        values = settings.get_values()
        self.assertEqual(values.get('location_type'), 'specific')
        self.assertEqual(values.get('stock_location_id'), self.specific_location.id)
        self.assertEqual(values.get('stock_type'), 'forecast')

        # Create new product template to verify defaults
        new_prod = self.Product.create({'name': 'New Defaulted Product'})
        self.assertEqual(new_prod.location_type, 'specific')
        self.assertEqual(new_prod.stock_location_id.id, self.specific_location.id)
        self.assertEqual(new_prod.stock_type, 'forecast')

    def test_website_sale_controller(self):
        """Test website sale controller get_stock_info and shop context enhancement."""
        controller = WebsiteSaleStockInfo()
        product = self.product_tmpl.product_variant_id

        # Storable product out of stock
        self.assertEqual(controller.get_stock_info(self.product_tmpl), 'out_of_stock')

        # Add inventory
        self.StockQuant.with_context(inventory_mode=True).create({
            'product_id': product.id,
            'location_id': self.specific_location.id,
            'inventory_quantity': 5,
        }).action_apply_inventory()
        self.assertEqual(controller.get_stock_info(self.product_tmpl), 'in_stock')

        # Non-storable product should return False
        service_tmpl = self.Product.create({
            'name': 'Service Product',
            'is_storable': False,
            'type': 'service',
        })
        self.assertFalse(controller.get_stock_info(service_tmpl))

        # Test controller shop() execution with mocked super
        mock_response = MagicMock()
        mock_response.qcontext = {'products': [self.product_tmpl, service_tmpl]}
        shop_func = getattr(controller.shop, '__wrapped__', controller.shop)
        with patch('odoo.addons.website_sale.controllers.main.WebsiteSale.shop', return_value=mock_response):
            res = shop_func(controller)
            self.assertIn('stocks', res.qcontext)
            self.assertEqual(res.qcontext['stocks'][self.product_tmpl], 'in_stock')
            self.assertFalse(res.qcontext['stocks'][service_tmpl])
