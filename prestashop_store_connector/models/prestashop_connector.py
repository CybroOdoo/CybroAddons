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
import logging
from xml.etree.ElementTree import ParseError

from prestapyt import PrestaShopWebServiceDict, PrestaShopWebServiceError
from requests.exceptions import RequestException

from odoo import fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# Errors a PrestaShop web service call can raise: an error answer from the
# shop, a network problem, or an answer that is not valid XML (e.g. a wrong
# URL returning an HTML page).
PRESTASHOP_ERRORS = (PrestaShopWebServiceError, RequestException, ParseError)


def _as_list(value):
    """The web service returns a dict for one record and a list for many."""
    return value if isinstance(value, list) else [value]


class PrestashopConnector(models.Model):
    """A class to represent the PrestaShop connector"""
    _name = "prestashop.connector"
    _description = "PrestaShop Connector"

    name = fields.Char(string='Instance Name', required=True,
                       help='The name of the instance')
    api_url = fields.Char(string="API URL", required=True,
                          help="The API URL to connect to")
    api_key = fields.Char(string="API Key", required=True,
                          help="The API key to connect with")
    state = fields.Selection(
        selection=[('not_connected', 'Not Connected'),
                   ('connected', 'Connected')],
        default="not_connected", help="State of the shop")
    company_id = fields.Many2one('res.company',
                                 default=lambda self: self.env.company)
    import_products_button = fields.Boolean(
        string="Import Products",
        help="Import products from PrestaShop")
    export_products_button = fields.Boolean(
        string="Export Products",
        help="Export products to PrestaShop")
    is_product_imported = fields.Boolean(
        help='Check if the product is imported or not')
    is_product_exported = fields.Boolean(
        help='Check if the product is exported or not')
    import_contacts_button = fields.Boolean(
        string='Import Contacts',
        help="Import contacts from PrestaShop")
    export_contacts_button = fields.Boolean(
        string='Export Contacts',
        help="Export contacts to PrestaShop")
    is_contacts_imported = fields.Boolean(
        help='Check if the contacts are imported or not'
    )
    is_contacts_exported = fields.Boolean(
        help='Check if the contacts are exported or not'
    )
    import_orders_button = fields.Boolean(
        string='Import Orders',
        help="Import orders from PrestaShop")
    export_orders_button = fields.Boolean(
        string='Export Orders',
        help="Export orders to PrestaShop")
    is_order_imported = fields.Boolean(
        help='Check if the order is imported or not'
    )
    is_order_exported = fields.Boolean(
        help='Check if the order is exported or not'
    )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _notify(message, notification_type, sticky=False):
        """Return a client action that shows a notification."""
        return {'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {'message': message,
                           'type': notification_type,
                           'sticky': sticky}}

    def _get_service(self):
        """Return a PrestaShop web service client for this instance."""
        return PrestaShopWebServiceDict(self.api_url, self.api_key)

    def _get_stock_location(self):
        """Return the stock location of the company's first warehouse."""
        company = self.company_id or self.env.company
        location = self.env['stock.warehouse'].search(
            [('company_id', '=', company.id)], limit=1).lot_stock_id
        if not location:
            raise UserError(self.env._(
                "No warehouse found for company %s. Create a warehouse "
                "before importing stock.", company.name))
        return location

    def _set_stock_quantity(self, product, quantity, location):
        """Set the on-hand quantity of ``product`` in ``location`` through
        an inventory adjustment, so that a stock move is recorded."""
        quant_model = self.env['stock.quant'].with_context(
            inventory_mode=True)
        quant = quant_model.search([
            ('product_id', '=', product.id),
            ('location_id', '=', location.id),
            ('lot_id', '=', False),
            ('package_id', '=', False),
            ('owner_id', '=', False)], limit=1)
        if quant:
            quant.inventory_quantity = quantity
        else:
            quant = quant_model.create({
                'product_id': product.id,
                'location_id': location.id,
                'inventory_quantity': quantity,
            })
        quant.action_apply_inventory()

    def write(self, vals):
        """Changing the credentials invalidates the connection test."""
        if ({'api_url', 'api_key'} & set(vals)) and 'state' not in vals:
            vals = dict(vals, state='not_connected')
        return super().write(vals)

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------
    def action_connect(self):
        """Method to connect PrestaShop with Odoo"""
        self.ensure_one()
        try:
            shop_info = self._get_service().get('shops')
        except PRESTASHOP_ERRORS as error:
            raise UserError(self.env._(
                "Could not connect to PrestaShop: %s", error)) from error
        if not shop_info:
            raise UserError(self.env._(
                "PrestaShop did not return any shop information. Check the "
                "API URL and the API key permissions."))
        self.write({'state': 'connected'})

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------
    def action_import_products(self):
        """Method to import products from PrestaShop to Odoo"""
        self.ensure_one()
        if self.state == 'not_connected':
            return self._notify(
                self.env._("The instance is not connected to PrestaShop."),
                'danger')
        try:
            presta = self._get_service()
            product_model = self.env['product.product']
            location = self._get_stock_location()
            product_list = presta.get('products')
            self.is_product_imported = False
            for product_summary in _as_list(
                    product_list['products']['product']):
                presta_id = product_summary['attrs']['id']
                product_data = presta.get('products', presta_id)['product']
                stock_availables = presta.get('stock_availables', options={
                    "filter[id_product]": presta_id})
                stock_available_id = _as_list(
                    stock_availables['stock_availables']['stock_available']
                )[0]['attrs']['id']
                available_quantity = float(presta.get(
                    'stock_availables',
                    stock_available_id)['stock_available']['quantity'])
                existing_product = product_model.search(
                    [('prestashop', '=', int(presta_id))], limit=1)
                if not existing_product:
                    self.is_product_imported = True
                    name = _as_list(
                        product_data['name']['language'])[0]['value']
                    odoo_product = product_model.create({
                        'name': name,
                        'list_price': product_data['price'],
                        'standard_price': product_data['wholesale_price'],
                        'type': 'consu',
                        'is_storable': True,
                        'weight': product_data['weight'],
                        'prestashop': int(presta_id),
                    })
                    self._set_stock_quantity(
                        odoo_product, available_quantity, location)
                elif existing_product.is_storable:
                    self._set_stock_quantity(
                        existing_product, available_quantity, location)
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error
        if self.is_product_imported:
            return self._notify(
                self.env._("Products imported successfully."), 'success')
        return self._notify(self.env._("There are no new products to import."),
                            'danger')

    def action_export_products(self):
        """Method to export products from Odoo into PrestaShop"""
        self.ensure_one()
        try:
            self.is_product_exported = False
            failed_products = []
            presta = self._get_service()
            for product in self.env['product.product'].search(
                    [('prestashop', '=', False)]):
                existing_product = presta.search(
                    'products', {'filter[id]': product.prestashop})
                if existing_product:
                    continue
                try:
                    price = product.lst_price
                    wholesale_price = product.standard_price
                    name = product.name
                    reference = (
                        product.description_sale
                        or product.default_code
                        or name)
                    # PrestaShop enforces a hard 64-character limit on
                    # Product.reference. Odoo fields like description_sale
                    # can easily exceed this, so truncate defensively
                    # rather than letting the API call fail outright.
                    reference = (reference or '')[:64]
                    languages = [
                        {'attrs': {'id': language_id}, 'value': name}
                        for language_id in ('1', '2', '3', '4')]
                    new_product = {
                        'product': {
                            'id_shop_default': '1',
                            'state': '1',
                            'price': round(price, 2),
                            'reference': reference,
                            'wholesale_price': wholesale_price,
                            'active': '1',
                            'available_for_order': '1',
                            'show_price': '1',
                            'indexed': '1',
                            'visibility': 'both',
                            'link_rewrite': {'language': languages},
                            'name': {'language': languages}}
                    }
                    created = presta.add('products', new_product)
                    product.write({
                        'prestashop': int(
                            created['prestashop']['product']['id'])
                    })
                    self.is_product_exported = True
                except PRESTASHOP_ERRORS as product_error:
                    # One bad product (bad field length, missing data,
                    # etc.) should not abort the whole export batch:
                    # record it and continue with the rest.
                    failed_products.append(
                        f"{product.display_name}: {product_error}")
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error

        if failed_products:
            _logger.warning(
                "PrestaShop export: %s product(s) failed: %s",
                len(failed_products), failed_products)

        if self.is_product_exported:
            message = self.env._("Products exported successfully.")
            if failed_products:
                message += " " + self.env._(
                    "%s product(s) were skipped due to errors. See the "
                    "server log for details.", len(failed_products))
            return self._notify(message, 'success')
        if failed_products:
            return self._notify(self.env._(
                "All %s candidate product(s) failed to export. See the "
                "server log for details.", len(failed_products)), 'danger')
        return self._notify(self.env._("There are no new products to export."),
                            'danger')

    # ------------------------------------------------------------------
    # Contacts
    # ------------------------------------------------------------------
    def action_import_contacts(self):
        """Method to import customers from PrestaShop to Odoo"""
        self.ensure_one()
        if self.state == 'not_connected':
            return self._notify(
                self.env._("The instance is not connected to PrestaShop."),
                'danger')
        try:
            presta = self._get_service()
            customers = presta.get('customers')
            self.is_contacts_imported = False
            for customer_summary in _as_list(
                    customers['customers']['customer']):
                presta_id = customer_summary['attrs']['id']
                customer = presta.get('customers', presta_id)['customer']
                existing_partner = self.env['res.partner'].search(
                    [('prestashop', '=', int(presta_id))], limit=1)
                if not existing_partner:
                    self.is_contacts_imported = True
                    self.env['res.partner'].create({
                        'name': f"{customer['firstname']} "
                                f"{customer['lastname']}",
                        'email': customer['email'],
                        'prestashop': int(customer['id']),
                    })
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error
        if self.is_contacts_imported:
            return self._notify(
                self.env._("Contacts imported successfully."), 'success')
        return self._notify(self.env._("There are no new contacts to import."),
                            'danger')

    def action_export_contacts(self):
        """Method to export customers from Odoo to PrestaShop"""
        self.ensure_one()
        if self.state == 'not_connected':
            return self._notify(
                self.env._("The instance is not connected to PrestaShop."),
                'danger')
        try:
            self.is_contacts_exported = False
            presta = self._get_service()
            for customer in self.env['res.partner'].search(
                    [('prestashop', '=', False)]):
                existing_customer = presta.search(
                    'customers', {'filter[id]': customer.prestashop})
                if existing_customer:
                    continue
                self.is_contacts_exported = True
                full_name = customer.name if customer.name else "nil nil"
                names = full_name.split()
                first_name = names[0]
                last_name = names[1] if len(names) > 1 else first_name
                if "." in first_name or "(" in first_name:
                    first_name = first_name.split(".")[0].split("(")[0]
                if "(" in last_name or "." in last_name:
                    last_name = last_name.split("(")[0].split(".")[0]
                email_to_use = customer.email or (
                    first_name + "_pleasechange@email.com")
                existing_email = presta.search(
                    'customers', {'filter[email]': email_to_use})

                if existing_email:
                    customer_prestashop_id = int(existing_email[0])
                else:
                    new_customer = {
                        'firstname': first_name,
                        'lastname': last_name,
                        'email': email_to_use,
                        'passwd': '',
                        'active': 1,
                        'company': customer.company_id.name if
                        customer.company_id.name else " ",
                        'id_default_group': 3,
                    }
                    created = presta.add(
                        'customers', {'customer': new_customer})
                    customer_prestashop_id = int(
                        created['prestashop']['customer']['id'])

                customer.write({'prestashop': customer_prestashop_id})
                address = {'address': {
                    'id_customer': customer_prestashop_id,
                    'id_country': presta.search('countries', {
                        'filter[name]': customer.country_id.name})[0]
                    if customer.country_id.name else 21,
                    'id_state': presta.search('states', {
                        'filter[name]': customer.state_id.name})[0]
                    if customer.state_id.name else 1,
                    'alias': 'my address',
                    'lastname': last_name,
                    'firstname': first_name,
                    'address1': customer.city if customer.city else
                    "please change",
                    'city': customer.city if customer.city else
                    "please change",
                }}
                presta.add('addresses', address)
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error
        if self.is_contacts_exported:
            return self._notify(
                self.env._("Contacts exported successfully."), 'success')
        return self._notify(self.env._("There are no new contacts to export."),
                            'danger')

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def _get_delivery_carrier(self):
        """Return the PrestaShop carrier, creating it when missing."""
        carrier_model = self.env['delivery.carrier']
        carrier = carrier_model.search(
            [('is_prestashop_carrier', '=', True)], limit=1)
        if carrier:
            return carrier
        product_model = self.env['product.product']
        delivery_product = product_model.search(
            [('is_delivery_product', '=', True),
             ('type', '=', 'service'),
             ('default_code', '=', 'Prestashop')], limit=1)
        if not delivery_product:
            delivery_product = product_model.create({
                'name': 'PrestaShop Delivery Charges',
                'default_code': 'Prestashop',
                'type': 'service',
                'is_delivery_product': True,
            })
        return carrier_model.create({
            'name': 'PrestaShop Delivery',
            'product_id': delivery_product.id,
            'is_prestashop_carrier': True,
        })

    def _get_discount_product(self):
        """Return the PrestaShop discount product, creating it if missing."""
        product_model = self.env['product.product']
        discount_product = product_model.search(
            [('is_discount_product', '=', True),
             ('type', '=', 'service')], limit=1)
        return discount_product or product_model.create({
            'name': 'PrestaShop Discounts',
            'type': 'service',
            'is_discount_product': True,
            'default_code': 'Prestashop',
        })

    def action_import_orders(self):
        """Method to import orders from PrestaShop to Odoo"""
        self.ensure_one()
        if self.state == 'not_connected':
            return self._notify(
                self.env._("The instance is not connected to PrestaShop."),
                'danger')
        try:
            presta = self._get_service()
            orders = presta.get('orders')
            self.is_order_imported = False
            for order_summary in _as_list(orders['orders']['order']):
                order = presta.get(
                    'orders', order_summary['attrs']['id'])['order']
                if str(order['current_state']) == '6':
                    continue
                order_id = int(order['id'])
                if self.env['sale.order'].search(
                        [('prestashop', '=', order_id)], limit=1):
                    continue
                self.is_order_imported = True
                partner = self.env['res.partner'].search(
                    [('prestashop', '=', int(order['id_customer']))],
                    limit=1)
                sale_order = self.env['sale.order'].create({
                    'prestashop': order_id,
                    'partner_id': partner.id,
                })
                shipping = float(order['total_shipping_tax_incl'])
                discount = float(order['total_discounts_tax_incl'])

                if shipping > 0.0:
                    sale_order.set_delivery_line(
                        self._get_delivery_carrier(), shipping)
                    sale_order.order_line.filtered('is_delivery').write(
                        {'tax_id': False})

                if discount > 0.0:
                    discount_product = self._get_discount_product()
                    sale_order.update({
                        'order_line': [fields.Command.create({
                            'product_id': discount_product.id,
                            'product_uom_qty': 1,
                            'price_unit': -discount,
                            'name': discount_product.name,
                            'sequence': 500,
                            'tax_id': False,
                        })]})

                sale_order.update({'order_line': [
                    fields.Command.create({
                        'product_id': self.env['product.product'].search(
                            [('prestashop', '=',
                              int(order_row['product_id']))], limit=1).id,
                        'product_uom_qty': order_row['product_quantity'],
                        'name': order_row['product_reference'],
                        'sequence': 1,
                        'tax_id': False,
                    }) for order_row in _as_list(
                        order['associations']['order_rows']['order_row'])
                ]})
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error
        if self.is_order_imported:
            return self._notify(
                self.env._("Orders imported successfully."), 'success')
        return self._notify(self.env._("There are no new orders to import."),
                            'danger')

    def action_export_orders(self):
        """Method to export orders from Odoo to PrestaShop"""
        self.ensure_one()
        if self.state == 'not_connected':
            return self._notify(
                self.env._("The instance is not connected to PrestaShop."),
                'danger')
        try:
            exported_orders = {}
            presta = self._get_service()
            self.is_order_exported = False
            skipped_orders = []

            for sale_order in self.env['sale.order'].search(
                    [('state', '=', 'sale')]):
                id_customer = sale_order.partner_id.prestashop

                id_address = presta.search(
                    "addresses", {'filter[id_customer]': id_customer})

                if id_address:
                    address_data = presta.get('addresses', id_address[0])
                    country_id = address_data['address'].get('id_country')
                    if country_id:
                        country_data = presta.get('countries', country_id)
                        if country_data['country']['active'] != '1':
                            skipped_orders.append(
                                f"{sale_order.name} (Inactive address "
                                f"country)")
                            continue

                if not id_address:
                    skipped_orders.append(
                        f"{sale_order.name} (No address in PrestaShop)")
                    continue

                if sale_order.order_line:
                    cart_list = [
                        {'id_product': order_line.product_id.prestashop,
                         'id_product_attribute': '0',
                         'id_address_delivery': id_address[0],
                         'id_customization': '0',
                         'price_with_tax': 115.00,
                         'quantity': order_line.product_uom_qty} for order_line
                        in sale_order.order_line
                    ]

                    existing_orders = presta.search('orders', {
                        'filter[id]': sale_order.prestashop})
                    if not existing_orders:
                        cart_data = {
                            'id_currency': 1,
                            'id_lang': 1,
                            'id_customer': id_customer,
                            'id_address_invoice': id_address[0],
                            'id_address_delivery': id_address[0],
                            'associations': {
                                'cart_rows': {'cart_row': cart_list}
                            }
                        }

                        grand_total = sum(
                            order_line.product_id.lst_price
                            * order_line.product_uom_qty
                            for order_line in sale_order.order_line)
                        total_products = sum(
                            sale_order.order_line.mapped('product_uom_qty'))

                        grand_total = round(grand_total, 2)
                        cart = presta.add('carts', {'cart': cart_data})
                        cart_id = cart['prestashop']['cart']['id']
                        new_order = {
                            'id_address_delivery': id_address[0],
                            'id_address_invoice': id_address[0],
                            'id_cart': cart_id,
                            'current_state': 1,
                            'id_currency': 1,
                            'id_lang': 1,
                            'id_customer': id_customer,
                            'id_carrier': 1,
                            'module': 'ps_wirepayment',
                            'payment': 'Bank Transfer',
                            'total_paid': grand_total,
                            'total_paid_real': grand_total,
                            'total_products': total_products,
                            'total_products_wt': grand_total,
                            'conversion_rate': 1,
                            'shipping_cost_tax_excl': 0,
                        }

                        self.is_order_exported = True
                        order = presta.add('orders', {'order': new_order})
                        exported_orders[sale_order] = int(
                            order['prestashop']['order']['id'])

            for sale_order, presta_order_id in exported_orders.items():
                sale_order.write({'prestashop': presta_order_id})
        except PRESTASHOP_ERRORS as error:
            raise UserError(
                self.env._("PrestaShop error: %s", error)) from error

        if self.is_order_exported:
            message = self.env._("Orders exported successfully.")
        else:
            message = self.env._("There are no new orders to export.")
        if skipped_orders:
            message += "\n" + self.env._("Skipped orders:") + "\n" + "\n".join(
                skipped_orders)
            return self._notify(message, 'warning', sticky=True)
        return self._notify(
            message, 'success' if self.is_order_exported else 'danger')
