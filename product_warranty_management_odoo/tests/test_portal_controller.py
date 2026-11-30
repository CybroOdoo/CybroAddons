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
from unittest.mock import patch, MagicMock
from odoo.http import Response
from odoo.tests.common import TransactionCase


class TestPortalController(TransactionCase):
    """Unit-level tests for PortalAccount controller (portal.py).
    Tests the ORM layer and data-building logic without making real HTTP requests."""

    def setUp(self):
        super().setUp()
        self.Claim = self.env['warranty.claim']

        self.partner = self.env['res.partner'].search(
            [('is_company', '=', True)], limit=1)
        if not self.partner:
            self.partner = self.env['res.partner'].create({
                'name': 'Portal Test Partner',
                'is_company': True,
            })

        self.product = self.env['product.product'].search(
            [('active', '=', True)], limit=1)
        if not self.product:
            self.skipTest("No product.product found in DB.")

        self.sale_order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
            })],
        })

    # ------------------------------------------------------------------
    # _prepare_home_portal_values – claim_count logic
    # ------------------------------------------------------------------

    def test_claim_count_for_partner_with_no_claims(self):
        """When a partner has no claims, search_count should return 0."""
        count = self.Claim.search_count(
            [('customer_id', '=', self.partner.id)])
        self.assertEqual(count, 0)

    def test_claim_count_for_partner_with_one_claim(self):
        """After creating one claim for a partner, search_count should return 1."""
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        count = self.Claim.search_count(
            [('customer_id', '=', self.partner.id)])
        self.assertEqual(count, 1)

    def test_claim_count_for_partner_with_multiple_claims(self):
        """Multiple claims for the same partner should all be counted."""
        for _ in range(3):
            self.Claim.create({
                'customer_id': self.partner.id,
                'product_id': self.product.id,
                'sale_order_id': self.sale_order.id,
            })
        count = self.Claim.search_count(
            [('customer_id', '=', self.partner.id)])
        self.assertEqual(count, 3)

    def test_claim_count_only_for_specific_partner(self):
        """claim_count must be scoped to the partner, not all claims."""
        other_partner = self.env['res.partner'].create({
            'name': 'Other Portal Partner',
            'is_company': True,
        })
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        self.Claim.create({
            'customer_id': other_partner.id,
            'product_id': self.product.id,
        })
        count_self = self.Claim.search_count(
            [('customer_id', '=', self.partner.id)])
        count_other = self.Claim.search_count(
            [('customer_id', '=', other_partner.id)])
        self.assertEqual(count_self, 1)
        self.assertEqual(count_other, 1)

    # ------------------------------------------------------------------
    # my_claims – claim_data structure
    # ------------------------------------------------------------------

    def test_claim_data_contains_expected_keys(self):
        """Each entry in claim_data must have customer_id, product_id,
        sale_order_id, and status keys."""
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })
        claims = self.Claim.sudo().search(
            [('customer_id', '=', self.partner.id)])
        claim_data = []
        for c in claims:
            claim_data.append({
                'customer_id': c.customer_id.name,
                'product_id': c.product_id.name,
                'sale_order_id': c.sale_order_id.name,
                'status': c.state,
            })
        for entry in claim_data:
            self.assertIn('customer_id', entry)
            self.assertIn('product_id', entry)
            self.assertIn('sale_order_id', entry)
            self.assertIn('status', entry)

    def test_claim_data_customer_name_is_string(self):
        """claim_data customer_id value must be the partner's name string."""
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        claims = self.Claim.sudo().search(
            [('customer_id', '=', self.partner.id)])
        for c in claims:
            entry = {'customer_id': c.customer_id.name}
            self.assertIsInstance(entry['customer_id'], str)

    def test_claim_data_status_is_valid_state(self):
        """claim_data status must be one of draft/approved/rejected."""
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        claims = self.Claim.sudo().search(
            [('customer_id', '=', self.partner.id)])
        valid_states = {'draft', 'approved', 'rejected'}
        for c in claims:
            self.assertIn(c.state, valid_states)

    def test_claim_data_empty_for_partner_with_no_claims(self):
        """When a partner has no claims, claim_data list must be empty."""
        new_partner = self.env['res.partner'].create({
            'name': 'No Claims Partner',
            'is_company': True,
        })
        claims = self.Claim.sudo().search(
            [('customer_id', '=', new_partner.id)])
        claim_data = [{
            'customer_id': c.customer_id.name,
            'product_id': c.product_id.name,
            'sale_order_id': c.sale_order_id.name,
            'status': c.state,
        } for c in claims]
        self.assertEqual(claim_data, [])

    def test_claim_data_status_reflects_approved(self):
        """claim_data status should reflect 'approved' after approval."""
        claim = self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        claim.action_approve_claim()
        claims = self.Claim.sudo().search([('id', '=', claim.id)])
        self.assertEqual(claims[0].state, 'approved')

    def test_claim_data_status_reflects_rejected(self):
        """claim_data status should reflect 'rejected' after rejection."""
        claim = self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        claim.action_reject_claim()
        claims = self.Claim.sudo().search([('id', '=', claim.id)])
        self.assertEqual(claims[0].state, 'rejected')

    # ------------------------------------------------------------------
    # _prepare_home_portal_values – integration via controller
    # ------------------------------------------------------------------

    def test_prepare_home_portal_values_adds_claim_count_key(self):
        """_prepare_home_portal_values should include 'claim_count' key in
        the returned dict when 'claim_count' is present in counters."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ):
            with patch.object(
                type(controller).__bases__[0],
                '_prepare_home_portal_values',
                return_value={}
            ):
                result = controller._prepare_home_portal_values(['claim_count'])
        self.assertIn('claim_count', result)

    def test_prepare_home_portal_values_claim_count_is_integer(self):
        """claim_count value in portal values must be an integer."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ):
            with patch.object(
                type(controller).__bases__[0],
                '_prepare_home_portal_values',
                return_value={}
            ):
                result = controller._prepare_home_portal_values(['claim_count'])
        self.assertIsInstance(result['claim_count'], int)

    def test_prepare_home_portal_values_without_claim_count(self):
        """When 'claim_count' is not in counters, it should not be added."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ):
            with patch.object(
                type(controller).__bases__[0],
                '_prepare_home_portal_values',
                return_value={}
            ):
                result = controller._prepare_home_portal_values(['order_count'])
        self.assertNotIn('claim_count', result)

    def test_prepare_home_portal_values_non_list_counters(self):
        """When counters is not a list, 'claim_count' should not be added."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ):
            with patch.object(
                type(controller).__bases__[0],
                '_prepare_home_portal_values',
                return_value={}
            ):
                result = controller._prepare_home_portal_values(None)
        self.assertNotIn('claim_count', result)

    def test_prepare_home_portal_values_count_matches_claims(self):
        """claim_count value must match the exact number of claims for the user."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id

        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ):
            with patch.object(
                type(controller).__bases__[0],
                '_prepare_home_portal_values',
                return_value={}
            ):
                result = controller._prepare_home_portal_values(['claim_count'])
        self.assertEqual(result.get('claim_count'), 2)

    # ------------------------------------------------------------------
    # my_claims – direct controller method invocation
    # ------------------------------------------------------------------

    def test_my_claims_controller_renders_template_with_data(self):
        """my_claims must call request.render with portal_warranty_claims."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id
        mock_request.render.return_value = Response()

        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
            'sale_order_id': self.sale_order.id,
        })

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ), patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.http.request', mock_request
        ):
            controller.my_claims()
            mock_request.render.assert_called_once()
            args, _kwargs = mock_request.render.call_args
            self.assertEqual(
                args[0],
                'product_warranty_management_odoo.portal_warranty_claims'
            )
            self.assertEqual(args[1].get('page_name'), 'claims')
            claim_data = args[1].get('claim_data', [])
            self.assertEqual(len(claim_data), 1)
            self.assertEqual(claim_data[0]['customer_id'], self.partner.name)
            self.assertEqual(claim_data[0]['product_id'], self.product.name)
            self.assertEqual(
                claim_data[0]['sale_order_id'], self.sale_order.name
            )
            self.assertEqual(claim_data[0]['status'], 'draft')

    def test_my_claims_controller_empty_when_no_claims(self):
        """my_claims must pass an empty claim_data list when user has no claims."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        empty_partner = self.env['res.partner'].create({
            'name': 'Zero Claims Portal Partner',
            'is_company': True,
        })
        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = empty_partner.id
        mock_request.render.return_value = Response()

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ), patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.http.request', mock_request
        ):
            controller.my_claims()
            mock_request.render.assert_called_once()
            args, _kwargs = mock_request.render.call_args
            self.assertEqual(args[1].get('claim_data'), [])

    def test_my_claims_controller_only_includes_current_user_claims(self):
        """my_claims must only include claims belonging to the logged in user."""
        from ..controllers.portal import PortalAccount
        controller = PortalAccount()
        other_partner = self.env['res.partner'].create({
            'name': 'Other User Partner',
            'is_company': True,
        })
        self.Claim.create({
            'customer_id': self.partner.id,
            'product_id': self.product.id,
        })
        self.Claim.create({
            'customer_id': other_partner.id,
            'product_id': self.product.id,
        })

        mock_request = MagicMock()
        mock_request.env = self.env
        mock_request.env.user = MagicMock()
        mock_request.env.user.partner_id.id = self.partner.id
        mock_request.render.return_value = Response()

        with patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.request', mock_request
        ), patch(
            'odoo.addons.product_warranty_management_odoo.controllers.'
            'portal.http.request', mock_request
        ):
            controller.my_claims()
            args, _kwargs = mock_request.render.call_args
            claim_data = args[1].get('claim_data', [])
            self.assertEqual(len(claim_data), 1)
            self.assertEqual(claim_data[0]['customer_id'], self.partner.name)

