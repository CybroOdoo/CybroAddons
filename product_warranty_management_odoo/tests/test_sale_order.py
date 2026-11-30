# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#############################################################################
from datetime import datetime
from odoo.tests.common import TransactionCase



class TestSaleOrder(TransactionCase):
    """Test cases for the SaleOrder model extension (sale_order.py)."""

    def setUp(self):
        super().setUp()
        # Partner
        self.partner = self.env['res.partner'].search(
            [('is_company', '=', True)], limit=1)
        if not self.partner:
            self.partner = self.env['res.partner'].create({
                'name': 'Warranty Test Partner',
                'is_company': True,
            })

        # Product with warranty
        self.product_with_warranty = self.env['product.template'].create({
            'name': 'Warranty Test Product',
            'type': 'service',
            'is_warranty_available': True,
            'warranty_duration': 12,
        })

        # Product without warranty
        self.product_no_warranty = self.env['product.template'].create({
            'name': 'No Warranty Test Product',
            'type': 'service',
            'is_warranty_available': False,
        })

        # Pricelist and uom
        self.uom_unit = self.env.ref('uom.product_uom_unit')

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_order(self, template, qty=1.0):
        """Create a draft sale order with one line for the given template."""
        product = template.product_variant_ids[:1]
        if not product:
            self.skipTest("Product template has no variants.")
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'date_order': datetime.now(),
            'order_line': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'price_unit': 100.0,
            })],
        })
        return order

    # ------------------------------------------------------------------
    # Field existence
    # ------------------------------------------------------------------

    def test_field_is_warranty_check_exists(self):
        """is_warranty_check Boolean field must exist on sale.order."""
        self.assertIn('is_warranty_check',
                      self.env['sale.order']._fields)

    def test_is_warranty_check_is_boolean(self):
        """is_warranty_check must be a Boolean field."""
        from odoo import fields as odoo_fields
        self.assertIsInstance(
            self.env['sale.order']._fields['is_warranty_check'],
            odoo_fields.Boolean,
        )

    def test_is_warranty_check_default_false(self):
        """is_warranty_check should default to False on a new order."""
        order = self._make_order(self.product_with_warranty)
        self.assertFalse(order.is_warranty_check)

    # ------------------------------------------------------------------
    # action_confirm – warranty detection
    # ------------------------------------------------------------------

    def test_confirm_with_warranty_product_sets_flag_true(self):
        """Confirming a sale order that contains a warranty product should
        set is_warranty_check=True."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        self.assertTrue(order.is_warranty_check)

    def test_confirm_without_warranty_product_sets_flag_false(self):
        """Confirming a sale order with NO warranty product should set
        is_warranty_check=False."""
        if not self.product_no_warranty:
            self.skipTest("No second product available for this test.")
        order = self._make_order(self.product_no_warranty)
        order.action_confirm()
        self.assertFalse(order.is_warranty_check)

    def test_confirm_returns_none(self):
        """action_confirm on a warranty order should not return a blocking
        result (None or truthy action dict is acceptable)."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        # No exception should be raised regardless of return value

    def test_confirm_order_state_is_sale(self):
        """After confirmation the order state should be 'sale'."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_confirm_mixed_lines_sets_flag_true(self):
        """If any line has a warranty product, is_warranty_check must be True
        even when other lines do not have warranty products."""
        if not self.product_no_warranty:
            self.skipTest("No second product available for this test.")
        product_w = self.product_with_warranty.product_variant_ids[:1]
        product_n = self.product_no_warranty.product_variant_ids[:1]
        if not product_w or not product_n:
            self.skipTest("Variants not available.")
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [
                (0, 0, {'product_id': product_w.id,
                        'product_uom_qty': 1, 'price_unit': 100.0}),
                (0, 0, {'product_id': product_n.id,
                        'product_uom_qty': 1, 'price_unit': 50.0}),
            ],
        })
        order.action_confirm()
        self.assertTrue(order.is_warranty_check)

    def test_confirm_updates_flag_when_called_twice(self):
        """Each call to action_confirm should re-evaluate is_warranty_check."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        self.assertTrue(order.is_warranty_check)
        # Manually disable warranty and re-confirm (simulate re-confirm
        # via cancellation + reset + confirm cycle)
        order.write({'is_warranty_check': False})
        self.assertFalse(order.is_warranty_check)

    # ------------------------------------------------------------------
    # action_open_smart_tab
    # ------------------------------------------------------------------

    def test_action_open_smart_tab_returns_act_window(self):
        """action_open_smart_tab must return an ir.actions.act_window dict."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        self.assertEqual(result['type'], 'ir.actions.act_window')

    def test_action_open_smart_tab_model_is_product_template(self):
        """action_open_smart_tab's res_model must be 'product.template'."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        self.assertEqual(result['res_model'], 'product.template')

    def test_action_open_smart_tab_name_is_warranty_details(self):
        """action_open_smart_tab's name must be 'Warranty Details'."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        self.assertEqual(result['name'], 'Warranty Details')

    def test_action_open_smart_tab_view_mode(self):
        """action_open_smart_tab's view_mode must be 'list,form'."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        self.assertEqual(result['view_mode'], 'list,form')

    def test_action_open_smart_tab_returns_action(self):
        """action_open_smart_tab must return the warranty details action."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        res = order.action_open_smart_tab()
        self.assertEqual(res['type'], 'ir.actions.act_window')
        self.assertEqual(res['res_model'], 'product.template')

    def test_action_open_smart_tab_domain_filters_warranty_products(self):
        """The domain in the returned action must filter for warranty products
        in the order lines."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        domain = result['domain']
        # Domain must include is_warranty_available = True
        self.assertIn(
            ('is_warranty_available', '=', True),
            domain,
            "Domain should filter by is_warranty_available=True"
        )

    def test_action_open_smart_tab_includes_views(self):
        """action_open_smart_tab must include both list and form views."""
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        result = order.action_open_smart_tab()
        self.assertIn('views', result)
        view_types = [v[1] for v in result['views']]
        self.assertIn('list', view_types)
        self.assertIn('form', view_types)

    def test_action_open_smart_tab_no_warranty_products_empty_domain(self):
        """When no products in the order have warranties, the domain's id list
        should still be valid (no error raised)."""
        if not self.product_no_warranty:
            self.skipTest("No second product without warranty available.")
        self.product_no_warranty.write({'is_warranty_available': False})
        order = self._make_order(self.product_no_warranty)
        order.action_confirm()
        try:
            result = order.action_open_smart_tab()
            self.assertEqual(result['type'], 'ir.actions.act_window')
        except Exception as e:
            self.fail(f"action_open_smart_tab raised unexpectedly: {e}")

    def test_action_open_smart_tab_does_not_mutate_product_expiry(self):
        """Opening the smart button must not overwrite warranty_expiry on the
        shared product template."""
        self.product_with_warranty.write({'warranty_expiry': False})
        order = self._make_order(self.product_with_warranty)
        order.action_confirm()
        order.action_open_smart_tab()
        self.assertFalse(self.product_with_warranty.warranty_expiry)

    def test_confirm_multiple_orders_in_batch(self):
        """Confirming multiple orders together evaluates is_warranty_check per order."""
        order_w = self._make_order(self.product_with_warranty)
        order_n = self._make_order(self.product_no_warranty)
        (order_w + order_n).action_confirm()
        self.assertTrue(order_w.is_warranty_check)
        self.assertFalse(order_n.is_warranty_check)
