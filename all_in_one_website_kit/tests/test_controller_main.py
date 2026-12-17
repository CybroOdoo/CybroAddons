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
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestMainController(HttpCase):
    """Test cases for Home controller extensions in all_in_one_website_kit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({
            'name': 'Main Controller Customer',
            'email': 'main_customer@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Main Controller Product',
            'type': 'consu',
            'list_price': 100.0,
            'website_published': True,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 4.0,
                    'price_unit': 100.0,
                })
            ]
        })
        cls.sale_order.action_confirm()
        # Returns can only be requested for delivered goods.
        delivery = cls.sale_order.picking_ids
        delivery.move_ids.write({'quantity': 4.0, 'picked': True})
        delivery.button_validate()

    def test_sale_return_success(self):
        """Test POST /sale_return creates sale.return and updates picking."""
        data = {
            'product': str(self.product.id),
            'order_id': str(self.sale_order.id),
            'qty': '2.0',
            'reason': 'Wrong dimensions',
        }
        response = self.url_open('/sale_return', data=data, allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/my/request-thank-you'))

        # Verify sale.return record creation
        ret_order = self.env['sale.return'].search([
            ('order_id', '=', self.sale_order.id),
            ('product_id', '=', self.product.id),
        ], order='id desc', limit=1)
        self.assertTrue(ret_order)
        self.assertEqual(ret_order.quantity, 2.0)
        self.assertEqual(ret_order.reason, 'Wrong dimensions')
        self.assertEqual(ret_order.state, 'draft')

        # Verify picking update
        picking = self.sale_order.picking_ids[0]
        self.assertEqual(picking.return_order_id, ret_order)
        self.assertFalse(picking.return_order_picking)

    def test_sale_return_not_found(self):
        """Test POST /sale_return with invalid product or order returns 404."""
        data_invalid_product = {
            'product': '9999999',
            'order_id': str(self.sale_order.id),
            'qty': '1.0',
            'reason': 'None',
        }
        res_prod = self.url_open('/sale_return', data=data_invalid_product)
        self.assertEqual(res_prod.status_code, 404)

        data_invalid_order = {
            'product': str(self.product.id),
            'order_id': '9999999',
            'qty': '1.0',
            'reason': 'None',
        }
        res_order = self.url_open('/sale_return', data=data_invalid_order)
        self.assertEqual(res_order.status_code, 404)

    def test_sale_return_no_moves(self):
        """Test POST /sale_return when order has no stock moves."""
        order_no_moves = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 1.0,
                })
            ]
        })
        data = {
            'product': str(self.product.id),
            'order_id': str(order_no_moves.id),
            'qty': '1.0',
            'reason': 'No stock move',
        }
        response = self.url_open('/sale_return', data=data, allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/my/request-thank-you'))

        ret_order = self.env['sale.return'].search([
            ('order_id', '=', order_no_moves.id)
        ])
        self.assertFalse(ret_order)

    def test_maintenance_request_thanks_page(self):
        """Test GET /my/request-thank-you renders thank you template."""
        response = self.url_open('/my/request-thank-you')
        self.assertEqual(response.status_code, 200)

    def _post_return(self, **overrides):
        data = {
            'product': str(self.product.id),
            'order_id': str(self.sale_order.id),
            'qty': '1.0',
            'reason': 'Invalid request',
        }
        data.update(overrides)
        return self.url_open('/sale_return', data=data, allow_redirects=False)

    def _assert_redirect_shop(self, response):
        self.assertIn(response.status_code, (302, 303))
        self.assertTrue(response.headers.get('Location', '').endswith('/shop'))

    def test_sale_return_invalid_parameters(self):
        """Non-numeric or non-positive parameters redirect to /shop."""
        self._assert_redirect_shop(self._post_return(qty='abc'))
        self._assert_redirect_shop(self._post_return(qty='0'))
        self._assert_redirect_shop(self._post_return(order_id='-1'))

    def test_sale_return_product_not_in_order(self):
        """A product that is not on the sale order redirects to /shop."""
        other = self.env['product.product'].create({
            'name': 'Not On Order', 'type': 'consu',
        })
        self._assert_redirect_shop(self._post_return(product=str(other.id)))

    def test_sale_return_quantity_exceeds_ordered(self):
        """Returning more than was ordered redirects to /shop."""
        self._assert_redirect_shop(self._post_return(qty='10.0'))
        self.assertFalse(self.env['sale.return'].search([
            ('order_id', '=', self.sale_order.id)]))
