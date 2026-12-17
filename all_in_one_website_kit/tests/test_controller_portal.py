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
import base64
import json
from unittest.mock import Mock, patch
from geopy import Nominatim

from odoo.tests import HttpCase, tagged
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.all_in_one_website_kit.controllers.portal import ReturnCustomerPortal


@tagged('post_install', '-at_install')
class TestPortalController(HttpCase):
    """Test cases for ReturnCustomerPortal controller in all_in_one_website_kit."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Portal Test User',
            'login': 'portal_controller_user',
            'email': 'portal_controller_user@example.com',
            'group_ids': [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

        cls.partner = cls.portal_user.partner_id
        cls.product = cls.env['product.product'].create({
            'name': 'Portal Return Product',
            'type': 'consu',
            'list_price': 60.0,
        })
        cls.sale_order = cls.env['sale.order'].create({
            'partner_id': cls.partner.id,
            'user_id': cls.env.user.id,
            'order_line': [
                (0, 0, {
                    'product_id': cls.product.id,
                    'product_uom_qty': 3.0,
                    'price_unit': 60.0,
                })
            ]
        })
        cls.sale_order.action_confirm()

        cls.sale_return = cls.env['sale.return'].create({
            'order_id': cls.sale_order.id,
            'product_id': cls.product.id,
            'partner_id': cls.partner.id,
            'quantity': 1.0,
            'state': 'confirm',
        })

    def test_prepare_portal_counter_values(self):
        """Test _prepare_portal_counter_values returns counter tuple for sale returns."""
        controller = ReturnCustomerPortal()
        with MockRequest(self.env):
            model_name, domain, access = controller._prepare_portal_counter_values('return_count')
        self.assertEqual(model_name, 'sale.return')
        self.assertEqual(access, 'sudo')
        self.assertIn(('user_id', '=', self.env.user.id), domain)

    def test_prepare_portal_counter_values_portal_user(self):
        """Portal users only count returns of their own commercial partner."""
        controller = ReturnCustomerPortal()
        with MockRequest(self.env(user=self.portal_user)):
            _model, domain, _access = controller._prepare_portal_counter_values('return_count')
        self.assertIn(('order_id.partner_id', 'child_of',
                       self.partner.commercial_partner_id.id), domain)

    def test_prepare_portal_counter_values_other_counter(self):
        """Other counters are delegated to the parent implementation."""
        controller = ReturnCustomerPortal()
        with MockRequest(self.env):
            model_name, _domain, _access = controller._prepare_portal_counter_values(
                'unknown_counter_xyz')
        self.assertFalse(model_name)

    def test_prepare_home_portal_values(self):
        """Test _prepare_home_portal_values counts return orders."""
        controller = ReturnCustomerPortal()
        with MockRequest(self.env):
            values = controller._prepare_home_portal_values(['return_count'])
            self.assertIn('return_count', values)
            self.assertGreaterEqual(values['return_count'], 1)

    def test_portal_my_sale_return(self):
        """Test GET /my/return_orders with sorting and filtering."""
        self.authenticate(self.portal_user.login, self.portal_user.login)

        # Default request
        res = self.url_open('/my/return_orders')
        self.assertEqual(res.status_code, 200)

        # Different sort options
        for sortby in ('date', 'name', 'sale'):
            res_sort = self.url_open(f'/my/return_orders?sortby={sortby}')
            self.assertEqual(res_sort.status_code, 200)

        # Different filter options
        for filterby in ('all', 'confirm', 'cancel', 'done'):
            res_filter = self.url_open(f'/my/return_orders?filterby={filterby}')
            self.assertEqual(res_filter.status_code, 200)

    def test_portal_my_return_detail_valid(self):
        """Test GET /my/return_orders/<id> displays return order."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open(f'/my/return_orders/{self.sale_return.id}')
        self.assertEqual(res.status_code, 200)
        self.assertIn(self.sale_return.name, res.text)

    def test_portal_my_return_detail_invalid(self):
        """Test GET /my/return_orders/<invalid_id> redirects to /my."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open('/my/return_orders/9999999', allow_redirects=False)
        self.assertIn(res.status_code, (302, 303))
        self.assertTrue(res.headers.get('Location', '').endswith('/my'))

    def test_portal_home(self):
        """Test GET /my and /my/home portal dashboard routes."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res_my = self.url_open('/my')
        self.assertEqual(res_my.status_code, 200)

        res_home = self.url_open('/my/home')
        self.assertEqual(res_home.status_code, 200)

    def test_portal_account_google_api_and_provider(self):
        """Test account route with google provider renders api key script."""
        self.env['ir.config_parameter'].sudo().set_str(
            'base_geolocalize.google_map_api_key', 'TEST_GOOGLE_KEY_123'
        )
        self.env['ir.config_parameter'].sudo().set_str(
            'base_geolocalize.geo_provider', 'google'
        )

        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open('/my/account')
        self.assertEqual(res.status_code, 200)
        self.assertIn('TEST_GOOGLE_KEY_123', res.text)

    def test_portal_account_openstreetmap_provider(self):
        """Test account route with openstreetmap provider renders Leaflet."""
        self.env['ir.config_parameter'].sudo().set_str(
            'base_geolocalize.geo_provider', 'openstreetmap'
        )

        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open('/my/account')
        self.assertEqual(res.status_code, 200)
        self.assertIn('leaflet', res.text)

    @patch.object(Nominatim, 'reverse')
    def test_geo_changer_success(self, mock_reverse):
        """Test /geo/change/<coordinates> returns converted address details."""
        mock_loc = Mock()
        mock_loc.raw = {
            'address': {
                'village': 'Sunny Village',
                'suburb': 'Downtown',
                'state': 'California',
                'country_code': 'us',
                'postcode': '90210',
            }
        }
        mock_reverse.return_value = mock_loc

        coords = json.dumps({'lat': 34.05, 'lng': -118.24})
        result = self.make_jsonrpc_request(f'/geo/change/{coords}')

        self.assertEqual(result.get('city'), 'Sunny Village')
        self.assertEqual(result.get('suburb'), 'Downtown')
        self.assertEqual(result.get('state'), 'California')
        self.assertEqual(result.get('country'), 'United States')
        self.assertEqual(result.get('p_code'), '90210')

    def test_geo_changer_fallback_error(self):
        """Test /geo/change with invalid json fallback to Undefined."""
        result = self.make_jsonrpc_request('/geo/change/invalid_json')
        self.assertEqual(result.get('city'), 'Undefined')
        self.assertEqual(result.get('country'), 'Undefined')

    @patch.object(Nominatim, 'geocode')
    @patch.object(Nominatim, 'reverse')
    def test_geo_location_success(self, mock_reverse, mock_geocode):
        """Test /geo/location/<address> returns coordinates."""
        mock_loc = Mock()
        mock_loc.latitude = 40.7128
        mock_loc.longitude = -74.0060
        mock_geocode.return_value = mock_loc

        mock_rev_loc = Mock()
        mock_rev_loc.raw = {
            'address': {
                'country_code': 'us',
                'postcode': '10001',
            }
        }
        mock_reverse.return_value = mock_rev_loc

        result = self.make_jsonrpc_request('/geo/location/New%20York')
        self.assertEqual(result.get('lat'), 40.7128)
        self.assertEqual(result.get('lng'), -74.0060)
        self.assertEqual(result.get('country'), 'United States')
        self.assertEqual(result.get('p_code'), '10001')

    def test_geo_location_not_found(self):
        """Test /geo/location when geocode returns None."""
        with patch.object(Nominatim, 'geocode', return_value=None):
            result = self.make_jsonrpc_request('/geo/location/UnknownPlaceXYZ')
            self.assertEqual(result.get('lat'), 0.0)
            self.assertEqual(result.get('lng'), 0.0)
            self.assertEqual(result.get('country'), 'Undefined')
            self.assertEqual(result.get('p_code'), 'Undefined')

    def test_portal_dashboard_data(self):
        """Test /portal/dashboard/data returns count metrics."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        result = self.make_jsonrpc_request('/portal/dashboard/data')

        self.assertIn('target', result)
        self.assertIn('target_po', result)
        self.assertIn('target_accounting', result)
        self.assertEqual(len(result['target']), 2)
        self.assertEqual(len(result['target_po']), 2)
        self.assertEqual(len(result['target_accounting']), 2)

    def test_portal_my_sale_return_internal_user_with_dates(self):
        """Internal users see their own returns, filtered by date range."""
        self.authenticate('admin', 'admin')
        res = self.url_open(
            '/my/return_orders?date_begin=2000-01-01&date_end=2999-12-31'
            '&sortby=unknown&filterby=unknown')
        self.assertEqual(res.status_code, 200)
        res_page = self.url_open('/my/return_orders/page/2')
        self.assertEqual(res_page.status_code, 200)

    def test_portal_my_return_detail_report_html(self):
        """GET /my/return_orders/<id>?report_type=html renders the report."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open(
            f'/my/return_orders/{self.sale_return.id}?report_type=html')
        self.assertEqual(res.status_code, 200)
        self.assertIn(self.sale_return.name, res.text)

    def test_portal_my_return_detail_report_pdf(self):
        """The portal PDF download points at an existing report."""
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open(
            f'/my/return_orders/{self.sale_return.id}?report_type=pdf&download=1')
        # Test mode renders PDF reports as HTML, so only the status is checked.
        self.assertEqual(res.status_code, 200)

    def test_sale_return_page_resize_to_48(self):
        """The resize_to_48 helper handles empty and real images."""
        controller = ReturnCustomerPortal()
        with MockRequest(self.env), patch.object(
                ReturnCustomerPortal, '_get_page_view_values',
                lambda self, order, token, values, *args, **kw: values):
            values = controller._sale_return_get_page_view_values(
                self.sale_return, None)
            resize = values['resize_to_48']
            self.assertTrue(resize(False))
            png = self.env['ir.binary']._placeholder()
            self.assertTrue(resize(base64.b64encode(png)))
        self.assertEqual(values['orders'], self.sale_return)

    def _set_dashboard_params(self, enabled):
        params = self.env['ir.config_parameter'].sudo()
        for key in ('is_show_project', 'is_show_recent_invoice_bill',
                    'is_show_recent_so_q', 'is_show_recent_po_rfq'):
            params.set_bool(f'portal_dashboard.{key}', enabled)

    def test_portal_home_internal_user_all_sections(self):
        """GET /my as an internal user with every dashboard section enabled."""
        self._set_dashboard_params(True)
        self.authenticate('admin', 'admin')
        res = self.url_open('/my')
        self.assertEqual(res.status_code, 200)

    def test_portal_home_portal_user_all_sections(self):
        """GET /my as a portal user with every dashboard section enabled."""
        self._set_dashboard_params(True)
        self.authenticate(self.portal_user.login, self.portal_user.login)
        res = self.url_open('/my/home')
        self.assertEqual(res.status_code, 200)

    def test_portal_dashboard_data_internal_user(self):
        """Internal users get dashboard counts scoped to their own records."""
        self.authenticate('admin', 'admin')
        result = self.make_jsonrpc_request('/portal/dashboard/data')
        self.assertEqual(len(result['target']), 2)
        self.assertEqual(len(result['target_po']), 2)
        self.assertEqual(len(result['target_accounting']), 2)

    def test_geo_location_geocode_error(self):
        """/geo/location falls back to defaults when geocoding raises."""
        with patch.object(Nominatim, 'geocode', side_effect=Exception('down')):
            result = self.make_jsonrpc_request('/geo/location/Anywhere')
        self.assertEqual(result.get('lat'), 0.0)
        self.assertEqual(result.get('country'), 'Undefined')

    def test_geo_location_reverse_error(self):
        """/geo/location keeps coordinates when reverse geocoding raises."""
        mock_loc = Mock(latitude=10.0, longitude=20.0)
        with patch.object(Nominatim, 'geocode', return_value=mock_loc), \
                patch.object(Nominatim, 'reverse', side_effect=Exception('down')):
            result = self.make_jsonrpc_request('/geo/location/Somewhere')
        self.assertEqual(result.get('lat'), 10.0)
        self.assertEqual(result.get('lng'), 20.0)
        self.assertEqual(result.get('country'), 'Undefined')
        self.assertEqual(result.get('p_code'), 'Undefined')
