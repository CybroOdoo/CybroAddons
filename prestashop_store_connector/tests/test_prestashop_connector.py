# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author:  Cybrosys Techno Solutions(<https://www.cybrosys.com>)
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
import functools
import inspect
from unittest.mock import MagicMock, patch

from prestapyt import PrestaShopWebServiceError

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from odoo.addons.prestashop_store_connector.models.prestashop_connector import (
    PrestashopConnector,
)

MODEL_PATH = (
    'odoo.addons.prestashop_store_connector.models.prestashop_connector')
SERVICE_PATH = MODEL_PATH + '.PrestaShopWebServiceDict'


@tagged('post_install', '-at_install')
class TestPrestashopConnector(TransactionCase):
    """Unit tests for the PrestaShop connector.

    The connector methods are called on a fake ``self`` so that no real
    PrestaShop webservice and no real records are needed.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.connector = cls.env['prestashop.connector'].create({
            'name': 'Test Shop',
            'api_url': 'https://test.prestashop.com',
            'api_key': 'TESTKEY123',
        })

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _fake_connector(self, state='connected'):
        fake = MagicMock()
        fake.api_url = self.connector.api_url
        fake.api_key = self.connector.api_key
        fake.state = state
        fake.is_product_imported = False
        fake.is_product_exported = False
        fake.is_contacts_imported = False
        fake.is_contacts_exported = False
        fake.is_order_imported = False
        fake.is_order_exported = False
        fake.write = MagicMock()
        models = {
            'product.product': MagicMock(),
            'stock.quant': MagicMock(),
            'stock.warehouse': MagicMock(),
            'res.partner': MagicMock(),
            'sale.order': MagicMock(),
            'delivery.carrier': MagicMock(),
            'choose.delivery.carrier': MagicMock(),
            'product.template': MagicMock(),
        }
        env = MagicMock()
        env.company.id = self.env.company.id
        env._ = lambda source, *args: source % args if args else source
        env.__getitem__.side_effect = lambda model: models[model]
        fake.env = env
        fake.company_id = self.env.company
        # Run the real helper methods on the fake record.
        for name in ('_notify', '_get_service', '_get_stock_location',
                     '_set_stock_quantity', '_get_delivery_carrier',
                     '_get_discount_product'):
            attr = inspect.getattr_static(PrestashopConnector, name)
            if isinstance(attr, staticmethod):
                setattr(fake, name, attr.__func__)
            else:
                setattr(fake, name, functools.partial(attr, fake))
        return fake

    @staticmethod
    def _service(**kwargs):
        service = MagicMock()
        for key, value in kwargs.items():
            setattr(service, key, value)
        return service

    def _run(self, method, fake, service):
        with patch(SERVICE_PATH, return_value=service):
            return getattr(PrestashopConnector, method)(fake)

    def _assert_notification(self, result, kind):
        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(result['params']['type'], kind)

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------
    def test_action_connect(self):
        fake = self._fake_connector(state='not_connected')
        service = self._service()
        service.get.return_value = {'shops': {'shop': 1}}
        self._run('action_connect', fake, service)
        fake.write.assert_called_once_with({'state': 'connected'})

    def test_action_connect_failure(self):
        fake = self._fake_connector(state='not_connected')
        service = self._service()
        service.get.side_effect = PrestaShopWebServiceError(
            'Connection Refused')
        with self.assertRaises(UserError):
            self._run('action_connect', fake, service)
        fake.write.assert_not_called()

    def test_action_connect_no_shop_information(self):
        fake = self._fake_connector(state='not_connected')
        service = self._service()
        service.get.return_value = {}
        with self.assertRaises(UserError):
            self._run('action_connect', fake, service)
        fake.write.assert_not_called()

    def test_write_credentials_resets_state(self):
        self.connector.write({'state': 'connected'})
        self.connector.write({'api_key': 'OTHERKEY'})
        self.assertEqual(self.connector.state, 'not_connected')

    def test_write_other_fields_keeps_state(self):
        self.connector.write({'state': 'connected'})
        self.connector.write({'name': 'Renamed Shop'})
        self.assertEqual(self.connector.state, 'connected')

    def test_write_on_many_records(self):
        other = self.env['prestashop.connector'].create({
            'name': 'Second Shop',
            'api_url': 'https://second.prestashop.com',
            'api_key': 'SECONDKEY',
        })
        both = self.connector | other
        both.write({'state': 'connected'})
        both.write({'api_url': 'https://changed.prestashop.com'})
        self.assertEqual(set(both.mapped('state')), {'not_connected'})

    # ------------------------------------------------------------------
    # Not connected / webservice errors
    # ------------------------------------------------------------------
    def test_actions_when_not_connected(self):
        for method in ('action_import_products', 'action_import_contacts',
                       'action_export_contacts', 'action_import_orders',
                       'action_export_orders'):
            with self.subTest(method=method):
                fake = self._fake_connector(state='not_connected')
                result = getattr(PrestashopConnector, method)(fake)
                self._assert_notification(result, 'danger')
                self.assertIn('not connected', result['params']['message'])

    def test_webservice_errors_raise_user_error(self):
        for method in ('action_import_products', 'action_export_products',
                       'action_import_contacts', 'action_export_contacts',
                       'action_import_orders', 'action_export_orders'):
            with self.subTest(method=method):
                fake = self._fake_connector()
                fake.env['product.product'].search.return_value = [MagicMock()]
                fake.env['res.partner'].search.return_value = [MagicMock()]
                fake.env['sale.order'].search.return_value = [MagicMock()]
                service = self._service()
                error = PrestaShopWebServiceError('boom')
                service.get.side_effect = error
                service.search.side_effect = error
                with self.assertRaises(UserError):
                    self._run(method, fake, service)

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------
    @staticmethod
    def _product_responses(stock_available):
        return [
            {'products': {'product': [{'attrs': {'id': '101'}}]}},
            {'product': {
                'price': '99.90', 'weight': '1.2',
                'wholesale_price': '55.00',
                'name': {'language': [{'value': 'Imported Product'}]}}},
            {'stock_availables': {'stock_available': stock_available}},
            {'stock_available': {'quantity': '5'}},
        ]

    def test_action_import_products(self):
        fake = self._fake_connector()
        product_model = fake.env['product.product']
        stock_model = fake.env['stock.quant']
        product_model.search.return_value = False
        product_model.create.return_value = MagicMock(id=11)
        # No existing quant for the new product in the stock location.
        stock_model.with_context.return_value.search.return_value = False
        service = self._service()
        service.get.side_effect = self._product_responses(
            {'attrs': {'id': '201'}})
        result = self._run('action_import_products', fake, service)
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_product_imported)
        product_model.create.assert_called_once()
        self.assertEqual(
            product_model.create.call_args[0][0]['prestashop'], 101)
        quant_model = stock_model.with_context.return_value
        stock_model.with_context.assert_called_with(inventory_mode=True)
        # Stock goes to the warehouse stock location, not a fixed id.
        location = fake.env['stock.warehouse'].search.return_value.lot_stock_id
        quant_model.create.assert_called_once_with({
            'product_id': 11,
            'location_id': location.id,
            'inventory_quantity': 5.0,
        })
        quant_model.create.return_value.action_apply_inventory \
            .assert_called_once()

    def test_action_import_products_multiple_stock_entries(self):
        fake = self._fake_connector()
        product_model = fake.env['product.product']
        product_model.search.return_value = False
        product_model.create.return_value = MagicMock(id=11)
        service = self._service()
        service.get.side_effect = self._product_responses(
            [{'attrs': {'id': '201'}}, {'attrs': {'id': '202'}}])
        result = self._run('action_import_products', fake, service)
        self._assert_notification(result, 'success')
        product_model.create.assert_called_once()

    def test_action_import_products_existing(self):
        fake = self._fake_connector()
        existing = MagicMock(id=11)
        fake.env['product.product'].search.return_value = existing
        quant_model = fake.env['stock.quant'].with_context.return_value
        quant = quant_model.search.return_value
        service = self._service()
        service.get.side_effect = self._product_responses(
            {'attrs': {'id': '201'}})
        result = self._run('action_import_products', fake, service)
        self._assert_notification(result, 'danger')
        self.assertFalse(fake.is_product_imported)
        fake.env['product.product'].create.assert_not_called()
        # Only the quant of the matched product and location is updated.
        domain = quant_model.search.call_args[0][0]
        self.assertIn(('product_id', '=', existing.id), domain)
        self.assertEqual(quant.inventory_quantity, 5.0)
        quant.action_apply_inventory.assert_called_once()

    def test_action_import_products_existing_not_storable(self):
        fake = self._fake_connector()
        existing = MagicMock(id=11, is_storable=False)
        fake.env['product.product'].search.return_value = existing
        service = self._service()
        service.get.side_effect = self._product_responses(
            {'attrs': {'id': '201'}})
        self._run('action_import_products', fake, service)
        fake.env['stock.quant'].with_context.return_value.search \
            .assert_not_called()

    def test_action_import_products_without_warehouse(self):
        fake = self._fake_connector()
        fake.env['stock.warehouse'].search.return_value.lot_stock_id = False
        service = self._service()
        with self.assertRaises(UserError):
            self._run('action_import_products', fake, service)
        service.get.assert_not_called()

    @staticmethod
    def _odoo_product(**kwargs):
        product = MagicMock()
        product.prestashop = 0
        product.lst_price = 150.0
        product.standard_price = 100.0
        product.name = 'Odoo Product'
        product.description_sale = False
        product.default_code = False
        for key, value in kwargs.items():
            setattr(product, key, value)
        return product

    def test_action_export_products(self):
        fake = self._fake_connector()
        product = self._odoo_product()
        fake.env['product.product'].search.return_value = [product]
        service = self._service()
        service.search.return_value = []
        service.add.return_value = {'prestashop': {'product': {'id': 999}}}
        result = self._run('action_export_products', fake, service)
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_product_exported)
        product.write.assert_called_once_with({'prestashop': 999})
        sent = service.add.call_args[0][1]['product']
        self.assertEqual(sent['reference'], 'Odoo Product')

    def test_action_export_products_reference_is_truncated(self):
        fake = self._fake_connector()
        product = self._odoo_product(description_sale='x' * 100)
        fake.env['product.product'].search.return_value = [product]
        service = self._service()
        service.search.return_value = []
        service.add.return_value = {'prestashop': {'product': {'id': 5}}}
        self._run('action_export_products', fake, service)
        sent = service.add.call_args[0][1]['product']
        self.assertEqual(len(sent['reference']), 64)

    def test_action_export_products_default_code_reference(self):
        fake = self._fake_connector()
        product = self._odoo_product(default_code='REF-1')
        fake.env['product.product'].search.return_value = [product]
        service = self._service()
        service.search.return_value = []
        service.add.return_value = {'prestashop': {'product': {'id': 5}}}
        self._run('action_export_products', fake, service)
        sent = service.add.call_args[0][1]['product']
        self.assertEqual(sent['reference'], 'REF-1')

    def test_action_export_products_already_exported(self):
        fake = self._fake_connector()
        product = self._odoo_product(prestashop=10)
        fake.env['product.product'].search.return_value = [product]
        service = self._service()
        service.search.return_value = [10]
        result = self._run('action_export_products', fake, service)
        self._assert_notification(result, 'danger')
        service.add.assert_not_called()
        product.write.assert_not_called()

    def test_action_export_products_all_fail(self):
        fake = self._fake_connector()
        product = self._odoo_product()
        fake.env['product.product'].search.return_value = [product]
        service = self._service()
        service.search.return_value = []
        service.add.side_effect = PrestaShopWebServiceError(
            'invalid field')
        result = self._run('action_export_products', fake, service)
        self._assert_notification(result, 'danger')
        self.assertIn('failed', result['params']['message'])
        self.assertFalse(fake.is_product_exported)

    def test_action_export_products_partial_failure(self):
        fake = self._fake_connector()
        good = self._odoo_product()
        bad = self._odoo_product(name='Bad Product')
        fake.env['product.product'].search.return_value = [bad, good]
        service = self._service()
        service.search.return_value = []
        service.add.side_effect = [
            PrestaShopWebServiceError('invalid field'),
            {'prestashop': {'product': {'id': 77}}},
        ]
        result = self._run('action_export_products', fake, service)
        self._assert_notification(result, 'success')
        self.assertIn('skipped', result['params']['message'])
        good.write.assert_called_once_with({'prestashop': 77})
        bad.write.assert_not_called()

    # ------------------------------------------------------------------
    # Contacts
    # ------------------------------------------------------------------
    @staticmethod
    def _customer_responses():
        return [
            {'customers': {'customer': [{'attrs': {'id': '301'}}]}},
            {'customer': {
                'lastname': 'Imported', 'firstname': 'Customer',
                'id': '301', 'email': 'imported@example.com'}},
        ]

    def test_action_import_contacts(self):
        fake = self._fake_connector()
        partner_model = fake.env['res.partner']
        partner_model.search.return_value = False
        service = self._service()
        service.get.side_effect = self._customer_responses()
        result = self._run('action_import_contacts', fake, service)
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_contacts_imported)
        partner_model.create.assert_called_once_with({
            'name': 'Customer Imported',
            'email': 'imported@example.com',
            'prestashop': 301,
        })

    def test_action_import_contacts_existing(self):
        fake = self._fake_connector()
        partner_model = fake.env['res.partner']
        partner_model.search.return_value = MagicMock(id=3)
        service = self._service()
        service.get.side_effect = self._customer_responses()
        result = self._run('action_import_contacts', fake, service)
        self._assert_notification(result, 'danger')
        self.assertFalse(fake.is_contacts_imported)
        partner_model.create.assert_not_called()

    @staticmethod
    def _odoo_customer(**kwargs):
        customer = MagicMock()
        customer.prestashop = 0
        customer.name = 'John Doe'
        customer.email = 'john.doe@example.com'
        customer.company_id.name = 'Cybrosys'
        customer.country_id.name = 'United States'
        customer.state_id.name = 'Texas'
        customer.city = 'Houston'
        for key, value in kwargs.items():
            setattr(customer, key, value)
        return customer

    def test_action_export_contacts(self):
        fake = self._fake_connector()
        customer = self._odoo_customer()
        fake.env['res.partner'].search.return_value = [customer]
        service = self._service()
        # customer by id, customer by email, country, state
        service.search.side_effect = [[], [], [21], [1]]
        service.add.return_value = {'prestashop': {'customer': {'id': 888}}}
        result = self._run('action_export_contacts', fake, service)
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_contacts_exported)
        customer.write.assert_called_once_with({'prestashop': 888})
        self.assertEqual(service.add.call_count, 2)
        address = service.add.call_args_list[1][0][1]['address']
        self.assertEqual(address['id_country'], 21)
        self.assertEqual(address['id_state'], 1)

    def test_action_export_contacts_existing_email(self):
        fake = self._fake_connector()
        customer = self._odoo_customer()
        fake.env['res.partner'].search.return_value = [customer]
        service = self._service()
        # customer by id, customer by email (found), country, state
        service.search.side_effect = [[], [77], [21], [1]]
        result = self._run('action_export_contacts', fake, service)
        self._assert_notification(result, 'success')
        customer.write.assert_called_once_with({'prestashop': 77})
        # Only the address is created, not a new customer
        self.assertEqual(service.add.call_count, 1)

    def test_action_export_contacts_defaults(self):
        fake = self._fake_connector()
        customer = self._odoo_customer(
            name='J.R. Smith(x)', email=False, city=False)
        customer.company_id.name = False
        customer.country_id.name = False
        customer.state_id.name = False
        fake.env['res.partner'].search.return_value = [customer]
        service = self._service()
        service.search.side_effect = [[], []]
        service.add.return_value = {'prestashop': {'customer': {'id': 5}}}
        result = self._run('action_export_contacts', fake, service)
        self._assert_notification(result, 'success')
        new_customer = service.add.call_args_list[0][0][1]['customer']
        self.assertEqual(new_customer['firstname'], 'J')
        self.assertEqual(new_customer['lastname'], 'Smith')
        self.assertEqual(new_customer['email'], 'J_pleasechange@email.com')
        address = service.add.call_args_list[1][0][1]['address']
        self.assertEqual(address['id_country'], 21)
        self.assertEqual(address['id_state'], 1)
        self.assertEqual(address['city'], 'please change')

    def test_action_export_contacts_already_exported(self):
        fake = self._fake_connector()
        customer = self._odoo_customer(prestashop=9)
        fake.env['res.partner'].search.return_value = [customer]
        service = self._service()
        service.search.return_value = [9]
        result = self._run('action_export_contacts', fake, service)
        self._assert_notification(result, 'danger')
        self.assertFalse(fake.is_contacts_exported)
        service.add.assert_not_called()

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    @staticmethod
    def _order_responses(order_rows, state=2, shipping='0.00',
                         discount='0.00'):
        return [
            {'orders': {'order': {'attrs': {'id': '601'}}}},
            {'order': {
                'current_state': state, 'id_customer': 42, 'id': '601',
                'total_shipping_tax_incl': shipping,
                'total_discounts_tax_incl': discount,
                'associations': {'order_rows': {'order_row': order_rows}}}},
        ]

    @staticmethod
    def _order_row(product_id=11):
        return {'product_id': product_id, 'product_quantity': 2,
                'product_reference': 'Imported row'}

    def _import_orders_env(self, fake):
        fake.env['res.partner'].search.return_value = MagicMock(id=42)
        fake.env['sale.order'].search.return_value = False
        fake.env['sale.order'].create.return_value = MagicMock(id=55)
        fake.env['product.product'].search.return_value = MagicMock(id=11)
        fake.env['product.product'].create.return_value = MagicMock(id=12)
        fake.env['delivery.carrier'].search.return_value = MagicMock(id=3)
        fake.env['delivery.carrier'].create.return_value = MagicMock(id=4)

    def _import_orders(self, fake, responses):
        service = self._service()
        service.get.side_effect = responses
        result = self._run('action_import_orders', fake, service)
        return result

    def test_action_import_orders(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        result = self._import_orders(
            fake, self._order_responses(self._order_row()))
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_order_imported)
        fake.env['sale.order'].create.assert_called_once_with(
            {'prestashop': 601, 'partner_id': 42})
        sale_order = fake.env['sale.order'].create.return_value
        sale_order.set_delivery_line.assert_not_called()

    def test_action_import_orders_multiple_rows(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        rows = [self._order_row(11), self._order_row(12)]
        result = self._import_orders(
            fake, self._order_responses(rows))
        self._assert_notification(result, 'success')
        sale_order = fake.env['sale.order'].create.return_value
        lines = sale_order.update.call_args[0][0]['order_line']
        self.assertEqual(len(lines), 2)

    def test_action_import_orders_list_of_orders(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        responses = self._order_responses(self._order_row())
        responses[0] = {'orders': {'order': [{'attrs': {'id': '601'}}]}}
        result = self._import_orders(fake, responses)
        self._assert_notification(result, 'success')

    def test_action_import_orders_with_shipping_and_discount(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        result = self._import_orders(
            fake, self._order_responses(
                self._order_row(), shipping='5.00', discount='2.00'))
        self._assert_notification(result, 'success')
        carrier = fake.env['delivery.carrier'].search.return_value
        sale_order = fake.env['sale.order'].create.return_value
        sale_order.set_delivery_line.assert_called_once_with(carrier, 5.0)
        fake.env['delivery.carrier'].create.assert_not_called()

    def test_action_import_orders_creates_carrier_and_products(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        fake.env['delivery.carrier'].search.return_value = False
        # delivery product, discount product, order row product
        fake.env['product.product'].search.side_effect = [
            False, False, MagicMock(id=11)]
        result = self._import_orders(
            fake, self._order_responses(
                self._order_row(), shipping='5.00', discount='2.00'))
        self._assert_notification(result, 'success')
        fake.env['delivery.carrier'].create.assert_called_once()
        self.assertEqual(fake.env['product.product'].create.call_count, 2)

    def test_action_import_orders_reuses_delivery_product(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        fake.env['delivery.carrier'].search.return_value = False
        result = self._import_orders(
            fake, self._order_responses(self._order_row(), shipping='5.00'))
        self._assert_notification(result, 'success')
        fake.env['product.product'].create.assert_not_called()
        fake.env['delivery.carrier'].create.assert_called_once()

    def test_action_import_orders_existing(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        fake.env['sale.order'].search.return_value = MagicMock(id=1)
        result = self._import_orders(
            fake, self._order_responses(self._order_row()))
        self._assert_notification(result, 'danger')
        self.assertFalse(fake.is_order_imported)
        fake.env['sale.order'].create.assert_not_called()

    def test_action_import_orders_skips_cancelled(self):
        fake = self._fake_connector()
        self._import_orders_env(fake)
        result = self._import_orders(
            fake, self._order_responses(self._order_row(), state='6'))
        self._assert_notification(result, 'danger')
        fake.env['sale.order'].create.assert_not_called()

    @staticmethod
    def _odoo_sale_order(prestashop_partner=701):
        partner = MagicMock()
        partner.prestashop = prestashop_partner
        order_line = MagicMock()
        order_line.product_id.prestashop = 801
        order_line.product_id.lst_price = 150.0
        order_line.product_uom_qty = 1
        lines = MagicMock()
        lines.__iter__.side_effect = lambda: iter([order_line])
        lines.mapped.return_value = [1]
        sale_order = MagicMock()
        sale_order.name = 'S00001'
        sale_order.partner_id = partner
        sale_order.order_line = lines
        sale_order.prestashop = 0
        return sale_order

    @staticmethod
    def _export_orders_service(country_active='1', addresses=None,
                               existing_orders=None):
        def get(resource, resource_id=None, **_kwargs):
            if resource == 'addresses':
                return {'address': {'id_country': '21'}}
            return {'country': {'active': country_active}}

        service = MagicMock()
        service.get.side_effect = get
        service.search.side_effect = [
            [55] if addresses is None else addresses,
            [] if existing_orders is None else existing_orders,
        ]
        service.add.side_effect = [
            {'prestashop': {'cart': {'id': 901}}},
            {'prestashop': {'order': {'id': 902}}},
        ]
        return service

    def test_action_export_orders(self):
        fake = self._fake_connector()
        sale_order = self._odoo_sale_order()
        fake.env['sale.order'].search.return_value = [sale_order]
        service = self._export_orders_service()
        result = self._run('action_export_orders', fake, service)
        self._assert_notification(result, 'success')
        self.assertTrue(fake.is_order_exported)
        sale_order.write.assert_called_once_with({'prestashop': 902})

    def test_action_export_orders_inactive_country(self):
        fake = self._fake_connector()
        sale_order = self._odoo_sale_order()
        fake.env['sale.order'].search.return_value = [sale_order]
        service = self._export_orders_service(country_active='0')
        result = self._run('action_export_orders', fake, service)
        self._assert_notification(result, 'warning')
        self.assertIn('Inactive address country', result['params']['message'])
        self.assertFalse(fake.is_order_exported)
        service.add.assert_not_called()

    def test_action_export_orders_without_address(self):
        fake = self._fake_connector()
        sale_order = self._odoo_sale_order()
        fake.env['sale.order'].search.return_value = [sale_order]
        service = self._export_orders_service(addresses=[])
        result = self._run('action_export_orders', fake, service)
        self._assert_notification(result, 'warning')
        self.assertIn('No address', result['params']['message'])
        service.add.assert_not_called()

    def test_action_export_orders_already_exported(self):
        fake = self._fake_connector()
        sale_order = self._odoo_sale_order()
        fake.env['sale.order'].search.return_value = [sale_order]
        service = self._export_orders_service(existing_orders=[902])
        result = self._run('action_export_orders', fake, service)
        self._assert_notification(result, 'danger')
        self.assertFalse(fake.is_order_exported)
        sale_order.write.assert_not_called()
