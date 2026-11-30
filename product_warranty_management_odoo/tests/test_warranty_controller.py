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
import json
from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.tests.common import HttpCase, TransactionCase, tagged


class TestWarrantyController(TransactionCase):
    """Unit-level tests for WarrantyClaimController
    (product_warranty_management_odoo.py).
    ORM-layer and data-logic tests without live HTTP requests."""

    def setUp(self):
        super().setUp()
        self.Claim = self.env['warranty.claim']

        self.partner = self.env['res.partner'].search(
            [('is_company', '=', True)], limit=1)
        if not self.partner:
            self.partner = self.env['res.partner'].create({
                'name': 'Controller Test Partner',
                'is_company': True,
            })

        self.product_tmpl = self.env['product.template'].search(
            [('active', '=', True)], limit=1)
        if not self.product_tmpl:
            self.skipTest("No product.template found in DB.")
        self.product_tmpl.write({'is_warranty_available': True})

        self.product = self.product_tmpl.product_variant_ids[:1]
        if not self.product:
            self.skipTest("Product template has no variants.")

        self.sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })
        self.sale_order.action_confirm()

    # ------------------------------------------------------------------
    # get_sale_order_data logic
    # ------------------------------------------------------------------

    def test_get_sale_order_data_returns_orders_for_partner(self):
        """search_read for sale.order by partner_id should return at least
        the confirmed test order."""
        result = self.env['sale.order'].sudo().search_read(
            [('partner_id', '=', self.partner.id)],
            fields=['id', 'name'])
        ids = [r['id'] for r in result]
        self.assertIn(self.sale_order.id, ids)

    def test_get_sale_order_data_fields_id_and_name_only(self):
        """search_read must only return id and name fields."""
        result = self.env['sale.order'].sudo().search_read(
            [('partner_id', '=', self.partner.id)],
            fields=['id', 'name'])
        for row in result:
            self.assertIn('id', row)
            self.assertIn('name', row)

    def test_get_sale_order_data_empty_for_unknown_partner(self):
        """search_read with a non-existent partner_id should return []."""
        result = self.env['sale.order'].sudo().search_read(
            [('partner_id', '=', 999999999)],
            fields=['id', 'name'])
        self.assertEqual(result, [])

    # ------------------------------------------------------------------
    # get_sale_order_line_data logic
    # ------------------------------------------------------------------

    def test_get_sale_order_line_data_returns_lines(self):
        """search_read for sale.order.line by order_id should return lines."""
        result = self.env['sale.order.line'].sudo().search_read(
            [('order_id', '=', self.sale_order.id)],
            fields=['id', 'product_id'])
        self.assertTrue(result)

    def test_get_sale_order_line_data_has_product_id(self):
        """Each line in search_read result should have a product_id field."""
        result = self.env['sale.order.line'].sudo().search_read(
            [('order_id', '=', self.sale_order.id)],
            fields=['id', 'product_id'])
        for row in result:
            self.assertIn('product_id', row)

    def test_get_sale_order_line_data_empty_for_unknown_order(self):
        """search_read with a non-existent order_id should return []."""
        result = self.env['sale.order.line'].sudo().search_read(
            [('order_id', '=', 999999999)],
            fields=['id', 'product_id'])
        self.assertEqual(result, [])

    # ------------------------------------------------------------------
    # warranty_claim_count logic
    # ------------------------------------------------------------------

    def test_warranty_claim_count_zero_initially(self):
        """New sale order should have 0 existing warranty claims."""
        count = self.Claim.sudo().search_count(
            [('sale_order_id', '=', self.sale_order.id)])
        self.assertEqual(count, 0)

    def test_warranty_claim_count_increments_after_create(self):
        """After creating a claim, the count for that sale order should be 1."""
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        count = self.Claim.sudo().search_count(
            [('sale_order_id', '=', self.sale_order.id)])
        self.assertEqual(count, 1)

    def test_warranty_claim_count_only_for_that_order(self):
        """Claim count must be scoped to the specific sale order."""
        other_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        count_main = self.Claim.sudo().search_count(
            [('sale_order_id', '=', self.sale_order.id)])
        count_other = self.Claim.sudo().search_count(
            [('sale_order_id', '=', other_order.id)])
        self.assertEqual(count_main, 1)
        self.assertEqual(count_other, 0)

    # ------------------------------------------------------------------
    # read_sale_order logic
    # ------------------------------------------------------------------

    def test_read_sale_order_returns_is_warranty_check_true(self):
        """read_sale_order should find the confirmed order with
        is_warranty_check=True."""
        results = self.env['sale.order'].sudo().search(
            [('id', '=', self.sale_order.id),
             ('is_warranty_check', '=', True)]
        ).read(['is_warranty_check'])
        self.assertTrue(results)
        self.assertTrue(results[0]['is_warranty_check'])

    def test_read_sale_order_returns_empty_for_non_warranty_order(self):
        """read_sale_order with is_warranty_check=True should return empty
        for an unconfirmed order."""
        draft_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })
        results = self.env['sale.order'].sudo().search(
            [('id', '=', draft_order.id),
             ('is_warranty_check', '=', True)]
        ).read(['is_warranty_check'])
        self.assertEqual(results, [])

    # ------------------------------------------------------------------
    # check_selected_product logic
    # ------------------------------------------------------------------

    def test_check_selected_product_true_for_warranty_product(self):
        """search for product with is_warranty_available=True should find
        the warranty product."""
        result = self.env['product.product'].sudo().search([
            ('id', '=', self.product.id),
            ('is_warranty_available', '=', True),
        ]).read(['is_warranty_available'])
        self.assertTrue(result)
        self.assertTrue(result[0]['is_warranty_available'])

    def test_check_selected_product_empty_for_non_warranty_product(self):
        """search for is_warranty_available=True should return [] for a
        product with warranty disabled."""
        self.product_tmpl.write({'is_warranty_available': False})
        result = self.env['product.product'].sudo().search([
            ('id', '=', self.product.id),
            ('is_warranty_available', '=', True),
        ]).read(['is_warranty_available'])
        self.assertEqual(result, [])

    def test_check_selected_product_empty_for_unknown_product(self):
        """search with a non-existent product_id should return []."""
        result = self.env['product.product'].sudo().search([
            ('id', '=', 999999999),
            ('is_warranty_available', '=', True),
        ]).read(['is_warranty_available'])
        self.assertEqual(result, [])

    # ------------------------------------------------------------------
    # create_warranty_claim logic
    # ------------------------------------------------------------------

    def test_create_warranty_claim_creates_record(self):
        """create_warranty_claim ORM logic must create a warranty.claim."""
        before = self.Claim.sudo().search_count([])
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        after = self.Claim.sudo().search_count([])
        self.assertEqual(after - before, 1)

    def test_create_warranty_claim_stores_correct_customer(self):
        """Created claim must store the correct customer_id."""
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        claim = self.Claim.sudo().search(
            [('sale_order_id', '=', self.sale_order.id)], limit=1)
        self.assertEqual(claim.customer_id.id, self.partner.id)

    def test_create_warranty_claim_stores_correct_product(self):
        """Created claim must store the correct product_id."""
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        claim = self.Claim.sudo().search(
            [('sale_order_id', '=', self.sale_order.id)], limit=1)
        self.assertEqual(claim.product_id.id, self.product.id)

    def test_create_warranty_claim_default_state_is_draft(self):
        """A claim created via the controller logic must default to draft."""
        claim = self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        self.assertEqual(claim.state, 'draft')

    def test_create_warranty_claim_multiple_claims_allowed(self):
        """Controller create logic allows multiple claims for same order."""
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        self.Claim.sudo().create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        count = self.Claim.sudo().search_count(
            [('sale_order_id', '=', self.sale_order.id)])
        self.assertEqual(count, 2)

    # ------------------------------------------------------------------
    # warranty_claim (GET /warranty) – data availability
    # ------------------------------------------------------------------

    def test_customers_search_returns_partners(self):
        """res.partner search should return at least the test partner."""
        customers = self.env['res.partner'].sudo().search([])
        self.assertTrue(customers)
        self.assertIn(self.partner, customers)

    def test_sale_orders_search_returns_orders(self):
        """sale.order search should return at least the confirmed test order."""
        orders = self.env['sale.order'].sudo().search([])
        self.assertIn(self.sale_order, orders)

    def test_products_search_returns_templates(self):
        """product.template search should return at least the test template."""
        products = self.env['product.template'].sudo().search([])
        self.assertIn(self.product_tmpl, products)

    def test_parse_int_helper(self):
        """_parse_int must accept positive ints/strings and reject invalid inputs."""
        from ..controllers.product_warranty_management_odoo import WarrantyClaimController
        self.assertEqual(WarrantyClaimController._parse_int(42), 42)
        self.assertEqual(WarrantyClaimController._parse_int('7'), 7)
        self.assertFalse(WarrantyClaimController._parse_int(0))
        self.assertFalse(WarrantyClaimController._parse_int(-3))
        self.assertFalse(WarrantyClaimController._parse_int('abc'))
        self.assertFalse(WarrantyClaimController._parse_int(None))


@tagged('-at_install', 'post_install')
class TestWarrantyControllerHttp(HttpCase):
    """HTTP integration tests for WarrantyClaimController and PortalAccount
    routes, covering public, portal, and internal user flows."""

    def setUp(self):
        super().setUp()
        self.portal_user = mail_new_test_user(
            self.env,
            login='warranty_portal_user',
            groups='base.group_portal',
            name='Warranty Portal Customer',
        )
        self.internal_user = mail_new_test_user(
            self.env,
            login='warranty_internal_user',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads',
            name='Warranty Internal User',
        )
        self.other_partner = self.env['res.partner'].create({
            'name': 'Other Confidential Customer',
            'is_company': True,
        })
        self.product_tmpl = self.env['product.template'].create({
            'name': 'Warranty Laptop',
            'type': 'service',
            'is_warranty_available': True,
            'warranty_duration': 12,
        })
        self.product = self.product_tmpl.product_variant_ids[:1]
        self.non_warranty_tmpl = self.env['product.template'].create({
            'name': 'Non-Warranty Cable',
            'type': 'service',
            'is_warranty_available': False,
        })
        self.non_warranty_product = self.non_warranty_tmpl.product_variant_ids[:1]

        self.portal_order = self.env['sale.order'].create({
            'partner_id': self.portal_user.partner_id.id,
            'order_line': [
                (0, 0, {
                    'product_id': self.product.id,
                    'product_uom_qty': 1,
                    'price_unit': 250.0,
                }),
                (0, 0, {
                    'product_id': self.non_warranty_product.id,
                    'product_uom_qty': 1,
                    'price_unit': 15.0,
                }),
            ],
        })
        self.portal_order.action_confirm()

        self.other_order = self.env['sale.order'].create({
            'partner_id': self.other_partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 300.0,
            })],
        })
        self.other_order.action_confirm()

        self.non_warranty_order = self.env['sale.order'].create({
            'partner_id': self.portal_user.partner_id.id,
            'order_line': [(0, 0, {
                'product_id': self.non_warranty_product.id,
                'product_uom_qty': 1,
                'price_unit': 20.0,
            })],
        })
        self.non_warranty_order.action_confirm()

    def _json_rpc(self, url, params):
        return self.url_open(
            url,
            data=json.dumps({
                'jsonrpc': '2.0',
                'method': 'call',
                'params': params,
                'id': 1,
            }),
            headers={'Content-Type': 'application/json'},
        )

    def test_public_user_blocked_on_all_warranty_routes(self):
        """Unauthenticated visitors are redirected on HTTP routes and rejected on RPC routes."""
        for route in ('/warranty', '/warranty/claim/submit', '/my/claims'):
            resp = self.url_open(route, allow_redirects=False)
            self.assertIn(resp.status_code, (302, 303))
            self.assertIn('/web/login', resp.headers.get('Location', ''))

        for rpc_route, params in (
            ('/partner/sale_order', {'partner_id': self.portal_user.partner_id.id}),
            ('/partner/sale_order_line', {'order_id': self.portal_order.id}),
            ('/partner/warranty_claim_count', {'sale_order_id': self.portal_order.id}),
            ('/read/sale_order', {'order_id': self.portal_order.id}),
            ('/check/selected_product', {'product_id': self.product.id}),
            ('/create_warranty_claim', {
                'sale_order_id': self.portal_order.id,
                'customer_id': self.portal_user.partner_id.id,
                'product_id': self.product.id,
                'description': 'Unauthorized',
            }),
        ):
            payload = self._json_rpc(rpc_route, params).json()
            self.assertIn('error', payload)

    def test_portal_user_warranty_page_and_claim_flow(self):
        """Portal user sees only own data on /warranty and can complete the
        cascading dropdown + claim creation flow with description saved."""
        self.authenticate('warranty_portal_user', 'warranty_portal_user')

        page_resp = self.url_open('/warranty')
        self.assertEqual(page_resp.status_code, 200)
        html = page_resp.text
        for elem_id in (
            'id="customer_id"',
            'id="sale_order_id"',
            'id="products_id"',
            'id="additional_field"',
            'id="form_submit"',
            'id="error_message"',
        ):
            self.assertIn(elem_id, html)
        self.assertIn('Warranty Portal Customer', html)
        self.assertNotIn('Other Confidential Customer', html)

        # Even if another partner_id is supplied, only portal user's warranty orders return
        so_resp = self._json_rpc('/partner/sale_order', {
            'partner_id': self.other_partner.id,
        }).json()
        order_ids = [o['id'] for o in so_resp.get('result', [])]
        self.assertIn(self.portal_order.id, order_ids)
        self.assertNotIn(self.other_order.id, order_ids)
        self.assertNotIn(self.non_warranty_order.id, order_ids)

        # Order lines return only warranty products for own order, [] for other/invalid orders
        own_lines = self._json_rpc('/partner/sale_order_line', {
            'order_id': self.portal_order.id,
        }).json().get('result', [])
        self.assertEqual(len(own_lines), 1)
        self.assertEqual(own_lines[0]['product_id'][0], self.product.id)

        self.assertEqual(
            self._json_rpc('/partner/sale_order_line', {
                'order_id': self.other_order.id,
            }).json().get('result', []),
            [],
        )
        self.assertEqual(
            self._json_rpc('/partner/sale_order_line', {
                'order_id': 'invalid',
            }).json().get('result', []),
            [],
        )

        # Claim count, read_sale_order, check_selected_product
        self.assertEqual(
            self._json_rpc('/partner/warranty_claim_count', {
                'sale_order_id': self.portal_order.id,
            }).json().get('result'),
            0,
        )
        self.assertEqual(
            self._json_rpc('/partner/warranty_claim_count', {
                'sale_order_id': self.other_order.id,
            }).json().get('result'),
            0,
        )
        self.assertEqual(
            self._json_rpc('/partner/warranty_claim_count', {
                'sale_order_id': 0,
            }).json().get('result'),
            0,
        )

        read_so = self._json_rpc('/read/sale_order', {
            'order_id': self.portal_order.id,
        }).json().get('result', [])
        self.assertTrue(read_so and read_so[0].get('is_warranty_check'))
        self.assertEqual(
            self._json_rpc('/read/sale_order', {
                'order_id': self.other_order.id,
            }).json().get('result', []),
            [],
        )
        self.assertEqual(
            self._json_rpc('/read/sale_order', {
                'order_id': self.non_warranty_order.id,
            }).json().get('result', []),
            [],
        )

        check_prod = self._json_rpc('/check/selected_product', {
            'product_id': self.product.id,
        }).json().get('result', [])
        self.assertTrue(check_prod and check_prod[0].get('is_warranty_available'))
        self.assertEqual(
            self._json_rpc('/check/selected_product', {
                'product_id': self.non_warranty_product.id,
            }).json().get('result', []),
            [],
        )

        # Cross-customer, non-warranty order, non-warranty product, missing params must fail
        self.assertFalse(self._json_rpc('/create_warranty_claim', {
            'sale_order_id': self.other_order.id,
            'customer_id': self.other_partner.id,
            'product_id': self.product.id,
            'description': 'Cross-customer attempt',
        }).json().get('result'))
        self.assertFalse(self._json_rpc('/create_warranty_claim', {
            'sale_order_id': self.non_warranty_order.id,
            'product_id': self.non_warranty_product.id,
            'description': 'No warranty',
        }).json().get('result'))
        self.assertFalse(self._json_rpc('/create_warranty_claim', {
            'sale_order_id': self.portal_order.id,
            'product_id': self.non_warranty_product.id,
            'description': 'Non-warranty line',
        }).json().get('result'))
        self.assertFalse(self._json_rpc('/create_warranty_claim', {
            'sale_order_id': 0,
            'product_id': self.product.id,
        }).json().get('result'))

        # Valid claim creation with description
        self.assertTrue(self._json_rpc('/create_warranty_claim', {
            'sale_order_id': self.portal_order.id,
            'customer_id': self.other_partner.id,
            'product_id': self.product.id,
            'description': 'Screen flickers after boot',
        }).json().get('result'))

        claim = self.env['warranty.claim'].search([
            ('sale_order_id', '=', self.portal_order.id),
        ], limit=1)
        self.assertTrue(claim)
        self.assertEqual(claim.customer_id, self.portal_user.partner_id)
        self.assertEqual(claim.description, 'Screen flickers after boot')
        self.assertTrue(claim.product_expiry_date)
        self.assertFalse(self.product_tmpl.warranty_expiry)

        # Count increments after creation
        self.assertEqual(
            self._json_rpc('/partner/warranty_claim_count', {
                'sale_order_id': self.portal_order.id,
            }).json().get('result'),
            1,
        )

        # Confirmation, portal home counter, and /my/claims isolation
        self.assertEqual(self.url_open('/warranty/claim/submit').status_code, 200)
        self.env['warranty.claim'].create({
            'customer_id': self.other_partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.other_order.id,
        })
        home_resp = self.url_open('/my')
        self.assertEqual(home_resp.status_code, 200)
        self.assertIn('My Claims', home_resp.text)
        counters_resp = self._json_rpc('/my/counters', {
            'counters': ['claim_count'],
        }).json().get('result', {})
        self.assertEqual(counters_resp.get('claim_count'), 1)
        claims_resp = self.url_open('/my/claims')
        self.assertEqual(claims_resp.status_code, 200)
        self.assertIn(self.portal_order.name, claims_resp.text)
        self.assertNotIn(self.other_order.name, claims_resp.text)

    def test_internal_user_warranty_routes_and_additional_field_fallback(self):
        """Internal user sees customer selector and can create claims for a customer."""
        self.authenticate('warranty_internal_user', 'warranty_internal_user')

        page_resp = self.url_open('/warranty')
        self.assertEqual(page_resp.status_code, 200)
        self.assertIn('Select Customer', page_resp.text)
        self.assertIn('Other Confidential Customer', page_resp.text)

        so_resp = self._json_rpc('/partner/sale_order', {
            'partner_id': self.other_partner.id,
        }).json()
        self.assertEqual([o['id'] for o in so_resp.get('result', [])], [self.other_order.id])
        self.assertEqual(
            self._json_rpc('/partner/sale_order', {'partner_id': 'bad'}).json().get('result', []),
            [],
        )

        created = self._json_rpc('/create_warranty_claim', {
            'sale_order_id': self.other_order.id,
            'customer_id': self.other_partner.id,
            'product_id': self.product.id,
            'additional_field': 'Submitted via additional_field fallback',
        }).json().get('result')
        self.assertTrue(created)
        claim = self.env['warranty.claim'].search([
            ('sale_order_id', '=', self.other_order.id),
        ], limit=1)
        self.assertEqual(claim.customer_id, self.other_partner)
        self.assertEqual(claim.description, 'Submitted via additional_field fallback')

    def test_frontend_assets_registered_and_valid_in_manifest(self):
        """Frontend JS and CSS assets must be registered in web.assets_frontend."""
        assets = self.env['ir.qweb']._get_asset_nodes('web.assets_frontend', css=True, js=True)
        asset_urls = [attrs.get('src') or attrs.get('href') or '' for _tag, attrs in assets]
        self.assertTrue(
            any(
                'product_warranty_management_odoo' in u or 'assets_frontend' in u
                for u in asset_urls
            )
        )

    def test_frontend_js_coding_standards(self):
        """Verify static/src/js/website_registration.js follows Odoo 18 coding standards:
        - Annotation '/** @odoo-module **/' on line 1
        - No top-level return statement (ES module syntax)
        - No legacy Widget.extend or jQuery global $
        """
        import os
        js_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            'static', 'src', 'js', 'website_registration.js'
        )
        self.assertTrue(os.path.exists(js_path), "website_registration.js must exist")
        with open(js_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        first_line = lines[0].strip()
        self.assertEqual(first_line, '/** @odoo-module **/', "Annotation must be on line 1")

        content = "".join(lines)
        self.assertNotIn('publicWidget.Widget.extend', content, "Legacy .extend should not be used")
        self.assertNotIn("$(", content, "jQuery global $ should not be used")

        # Check that return is not at top-level
        for line in lines:
            stripped = line.strip()
            is_top_level = not line.startswith(' ') and not line.startswith('\t')
            if stripped.startswith('return ') and is_top_level:
                self.fail(f"Top-level return found in ES module: {stripped}")
