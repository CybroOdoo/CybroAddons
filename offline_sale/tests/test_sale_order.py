################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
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
################################################################################
from unittest.mock import patch

from markupsafe import Markup

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged('post_install', '-at_install')
class TestOfflineSaleOrder(TransactionCase):
    """Tests for the offline synchronization methods of sale.order."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.SaleOrder = cls.env['sale.order']
        cls.partner = cls.env['res.partner'].create({
            'name': 'Test Partner',
            'phone': '+1234567890',
            'email': 'test@example.com',
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Test Offline Product',
            'list_price': 100.0,
            'type': 'consu',
            'invoice_policy': 'order',
        })
        cls.product_delivery = cls.env['product.product'].create({
            'name': 'Test Delivered Product',
            'list_price': 50.0,
            'type': 'consu',
            'invoice_policy': 'delivery',
        })
        cls.tax = cls.env['account.tax'].create({
            'name': 'Test Tax 10%',
            'amount': 10.0,
            'amount_type': 'percent',
        })
        if not cls.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash')),
            ('company_id', '=', cls.env.company.id),
        ], limit=1):
            cls.env['account.journal'].create({
                'name': 'Test Bank Journal',
                'type': 'bank',
                'code': 'TBJ',
            })

    def _order_data(self, uid, **values):
        data = {
            'uid': uid,
            'partner_id': self.partner.id,
            'state': 'confirmed',
            'lines': [{
                'product_id': self.product.id,
                'qty': 1,
                'price_unit': 100.0,
                'discount': 0.0,
                'tax_ids': [self.tax.id],
            }],
            'amount_paid': 110.0,
        }
        data.update(values)
        return data

    def _sync(self, orders, partners=None):
        return self.SaleOrder.create_from_offline(orders, partners or [])

    def test_prepare_offline_partner_vals(self):
        vals = self.SaleOrder._prepare_offline_partner_vals({
            'partner_name': 'New Offline Partner',
            'partner_phone': '0987654321',
            'email': 'offline@example.com',
        })
        self.assertEqual(vals['name'], 'New Offline Partner')
        self.assertEqual(vals['phone'], '0987654321')
        self.assertEqual(vals['email'], 'offline@example.com')
        self.assertEqual(
            self.SaleOrder._prepare_offline_partner_vals({})['name'], 'Offline Customer')

    def test_get_or_create_offline_partner_matching(self):
        """Existing partners are matched by email, phone, or name and street."""
        by_email = self.SaleOrder._get_or_create_offline_partner(
            'OFF-1', {'name': 'Other name', 'email': 'test@example.com'})
        self.assertEqual(by_email, self.partner)
        by_phone = self.SaleOrder._get_or_create_offline_partner(
            'OFF-2', {'name': 'Other name', 'phone': '+1234567890'})
        self.assertEqual(by_phone, self.partner)
        street_partner = self.env['res.partner'].create({
            'name': 'Street Partner', 'street': 'Main Street 1', 'city': 'Kochi'})
        by_street = self.SaleOrder._get_or_create_offline_partner(
            'OFF-3', {'name': 'Street Partner', 'street': 'Main Street 1', 'city': 'Kochi'})
        self.assertEqual(by_street, street_partner)

    def test_get_or_create_offline_partner_new(self):
        new_partner = self.SaleOrder._get_or_create_offline_partner(
            'OFF-4', {'name': 'Created Partner', 'phone': '333', 'email': 'created@abc.com'})
        self.assertTrue(new_partner.exists())
        self.assertNotEqual(new_partner, self.partner)
        self.assertEqual(new_partner.name, 'Created Partner')
        only_name = self.SaleOrder._get_or_create_offline_partner('OFF-5')
        self.assertEqual(only_name.name, 'Offline Customer')

    def test_create_confirmed_paid_order(self):
        result = self._sync([self._order_data('tmp_order_1', backend_note='Test <b>offline</b> note')])
        order_result = result['orders'][0]
        self.assertEqual(order_result['status'], 'created', order_result.get('message'))
        order = self.SaleOrder.browse(order_result['id'])
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.offline_uid, 'tmp_order_1')
        self.assertEqual(order.order_line.tax_id, self.tax)
        invoice = order.invoice_ids
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, 'posted')
        self.assertIn(invoice.payment_state, ('paid', 'in_payment'))
        note = order.message_ids.filtered(lambda m: 'Offline Backend Note' in (m.body or ''))
        self.assertTrue(note)
        # The note is escaped, the HTML typed on the terminal is not rendered
        self.assertIn('&lt;b&gt;offline&lt;/b&gt;', note.body)

    def test_create_partial_and_unpaid_orders(self):
        result = self._sync([
            self._order_data('tmp_partial', amount_paid=50.0),
            self._order_data('tmp_unpaid', amount_paid=0.0),
        ])
        partial, unpaid = (self.SaleOrder.browse(r['id']) for r in result['orders'])
        self.assertEqual(partial.invoice_ids.payment_state, 'partial')
        self.assertAlmostEqual(partial.invoice_ids.amount_residual, 60.0)
        self.assertEqual(unpaid.invoice_ids.state, 'posted')
        self.assertEqual(unpaid.invoice_ids.payment_state, 'not_paid')

    def test_create_draft_then_update_and_confirm(self):
        result = self._sync([self._order_data('tmp_draft', state='draft')])
        order = self.SaleOrder.browse(result['orders'][0]['id'])
        self.assertEqual(order.state, 'draft')
        self.assertFalse(order.invoice_ids)
        update = self._sync([self._order_data(
            'tmp_draft', lines=[{'product_id': self.product.id, 'qty': 2, 'price_unit': 80.0}],
            amount_paid=160.0)])
        self.assertEqual(update['orders'][0]['status'], 'updated')
        self.assertEqual(order.state, 'sale')
        self.assertEqual(order.order_line.product_uom_qty, 2)
        self.assertEqual(order.amount_untaxed, 160.0)
        # A second sync of a confirmed order keeps it and does not pay twice
        again = self._sync([self._order_data('tmp_draft', amount_paid=160.0)])
        self.assertEqual(again['orders'][0]['status'], 'existing')
        self.assertEqual(len(order.invoice_ids), 1)

    def test_delivery_policy_product_is_invoiced(self):
        result = self._sync([self._order_data('tmp_delivery', lines=[{
            'product_id': self.product_delivery.id, 'qty': 3, 'price_unit': 50.0,
        }], amount_paid=150.0)])
        order = self.SaleOrder.browse(result['orders'][0]['id'])
        self.assertEqual(order.order_line.qty_delivered, 3)
        self.assertEqual(order.invoice_ids.amount_untaxed, 150.0)

    @mute_logger('odoo.addons.offline_sale.models.sale_order')
    def test_offline_partner_and_errors(self):
        result = self._sync([
            self._order_data('tmp_new_partner', partner_id='OFF-100'),
            self._order_data('tmp_unknown_partner', partner_id='OFF-200', name='Walk-in'),
            self._order_data('tmp_no_partner', partner_id=False),
            self._order_data('tmp_bad_partner', partner_id='OFF-300'),
            self._order_data(False),
        ], [
            {'id': 'OFF-100', 'name': 'Offline Buyer', 'email': 'buyer@example.com'},
            {'id': 'OFF-300', 'name': 'Other Buyer', 'email': 'other.buyer@example.com'},
            {'name': 'No offline id'},
        ])
        statuses = {r['uid']: r for r in result['orders']}
        self.assertEqual(len(result['orders']), 4)
        self.assertEqual(statuses['tmp_new_partner']['status'], 'created')
        buyer = self.SaleOrder.browse(statuses['tmp_new_partner']['id']).partner_id
        self.assertEqual(buyer.email, 'buyer@example.com')
        self.assertIn({'offline_id': 'OFF-100', 'id': buyer.id}, result['partners'])
        self.assertEqual(statuses['tmp_unknown_partner']['status'], 'created')
        self.assertEqual(statuses['tmp_no_partner']['message'], 'Missing Partner Selection')
        self.assertEqual(statuses['tmp_bad_partner']['status'], 'created')

    @mute_logger('odoo.addons.offline_sale.models.sale_order')
    def test_partner_creation_error_rejects_order(self):
        """An order whose offline customer could not be created is rejected."""
        with patch.object(
            type(self.env['res.partner']), 'create',
            side_effect=ValidationError('Invalid customer'),
        ):
            result = self._sync(
                [self._order_data('tmp_partner_error', partner_id='OFF-400')],
                [{'id': 'OFF-400', 'name': 'Broken Buyer'}])
        self.assertEqual(result['partners'][0]['error'], 'Invalid customer')
        order_result = result['orders'][0]
        self.assertEqual(order_result['status'], 'error')
        self.assertIn('Partner creation failed', order_result['message'])
        self.assertFalse(self.SaleOrder.search([('offline_uid', '=', 'tmp_partner_error')]))

    @mute_logger('odoo.addons.offline_sale.models.sale_order')
    def test_sync_error_is_isolated(self):
        """A failing order is reported and does not stop the other orders."""
        result = self._sync([
            self._order_data('tmp_bad_product', lines=[{'product_id': 'abc'}]),
            self._order_data('tmp_good'),
        ])
        statuses = {r['uid']: r['status'] for r in result['orders']}
        self.assertEqual(statuses, {'tmp_bad_product': 'error', 'tmp_good': 'created'})

    def test_pay_backend_order(self):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'price_unit': 100.0})],
        })
        result = self._sync([{
            'uid': 'tmp_backend', 'backend_order_id': order.id, 'state': 'confirmed',
            'amount_paid': order.amount_total, 'backend_note': 'Paid at the counter',
        }, {
            'uid': 'tmp_missing', 'backend_order_id': 999999999, 'state': 'confirmed',
        }])
        statuses = {r['uid']: r for r in result['orders']}
        self.assertEqual(statuses['tmp_backend']['status'], 'paid_existing')
        self.assertEqual(order.state, 'sale')
        self.assertIn(order.invoice_ids.payment_state, ('paid', 'in_payment'))
        self.assertEqual(statuses['tmp_missing']['message'], 'Backend order not found')
        self.assertNotIn(order.id, [o['id'] for o in self.SaleOrder.get_pending_sale_orders()])

    def test_payment_errors(self):
        order = self.SaleOrder.create({'partner_id': self.partner.id})
        with self.assertRaises(UserError):
            self.SaleOrder._process_offline_invoice_payment(order, {'amount_paid': 10})
        order_with_line = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': self.product.id, 'price_unit': 10.0})],
        })
        order_with_line.action_confirm()
        self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash')),
            ('company_id', '=', self.env.company.id),
        ]).write({'type': 'general'})
        with self.assertRaises(UserError):
            self.SaleOrder._process_offline_invoice_payment(order_with_line, {'amount_paid': 10})

    def test_get_pending_sale_orders(self):
        order = self.SaleOrder.create({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id,
                'product_uom_qty': 1,
                'price_unit': 100.0,
                'discount': 10.0,
            })],
        })
        order.action_confirm()
        pending = {o['id']: o for o in self.SaleOrder.get_pending_sale_orders()}
        self.assertIn(order.id, pending)
        self.assertEqual(pending[order.id]['amount_residual'], order.amount_total)
        self.assertEqual(pending[order.id]['lines'][0]['discount'], 10.0)
        self.assertTrue(pending[order.id]['date'])

    def test_get_offline_data(self):
        data = self.SaleOrder.get_offline_data()
        for key in ('products', 'partners', 'categories', 'company', 'employees',
                    'payment_terms', 'taxes'):
            self.assertIn(key, data)
        self.assertIn(self.product.id, [p['id'] for p in data['products']])
        self.assertIn(self.tax.id, [t['id'] for t in data['taxes']])
        self.assertEqual(data['company']['name'], self.env.company.name)
        for employee in data['employees']:
            self.assertNotIn('pin', employee)

    def test_employee_pin(self):
        if 'hr.employee' not in self.env:
            self.assertEqual(self.SaleOrder._get_offline_employees(), [])
            self.assertFalse(self.SaleOrder.verify_offline_employee_pin(1, '1234'))
            return
        employee = self.env['hr.employee'].create({'name': 'Cashier', 'pin': '1234'})
        employees = {e['id']: e for e in self.SaleOrder._get_offline_employees()}
        self.assertTrue(employees[employee.id]['has_pin'])
        self.assertNotIn('pin', employees[employee.id])
        self.assertTrue(self.SaleOrder.verify_offline_employee_pin(employee.id, '1234'))
        self.assertFalse(self.SaleOrder.verify_offline_employee_pin(employee.id, '0000'))
        self.assertFalse(self.SaleOrder.verify_offline_employee_pin(999999999, '1234'))

    def test_send_offline_receipt_mail(self):
        result = self._sync([self._order_data('tmp_mail')])
        order = self.SaleOrder.browse(result['orders'][0]['id'])
        self.assertTrue(self.SaleOrder.send_offline_receipt_mail(
            'tmp_mail', 'test@example.com', 'My receipt', 'Hello\n<script>x</script>'))
        message = order.message_ids[0]
        self.assertEqual(message.subject, 'My receipt')
        self.assertEqual(message.partner_ids, self.partner)
        self.assertEqual(message.attachment_ids.name, 'Receipt_tmp_mail.pdf')
        self.assertNotIn('<script>', message.body)
        # Another address gets its own contact, the default text is used
        self.SaleOrder.send_offline_receipt_mail('tmp_mail', 'other@example.com')
        message = order.message_ids[0]
        self.assertEqual(message.partner_ids.email, 'other@example.com')
        self.assertIsInstance(message.body, Markup)
        self.assertIn(order.name, message.body)
        with self.assertRaises(UserError):
            self.SaleOrder.send_offline_receipt_mail('unknown_uid', 'test@example.com')
        with self.assertRaises(UserError):
            self.SaleOrder.send_offline_receipt_mail('tmp_mail', ' ')
