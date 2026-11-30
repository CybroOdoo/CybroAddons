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
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tools import email_normalize as tools_email_normalize
from odoo.tools import plaintext2html

_logger = logging.getLogger(__name__)

# Errors that reject one offline record without stopping the whole sync
OFFLINE_SYNC_ERRORS = (UserError, ValidationError, ValueError, TypeError)

# Maximum number of records of each kind sent to the offline terminal cache
OFFLINE_DATA_LIMIT = 5000


class SaleOrder(models.Model):
    """Inherit Sale Orders to support offline sales synchronization."""
    _inherit = 'sale.order'

    offline_uid = fields.Char('Offline UID', readonly=True, copy=False)

    @api.model
    def _prepare_offline_partner_vals(self, data):
        """Prepare partner values from offline customer data."""
        vals = {
            'name': data.get('name') or data.get('partner_name') or 'Offline Customer',
            'street': data.get('street') or data.get('partner_street') or '',
            'city': data.get('city') or data.get('partner_city') or '',
            'zip': data.get('zip') or data.get('partner_zip') or '',
            'phone': data.get('phone') or data.get('partner_phone') or '',
            'email': data.get('email') or data.get('partner_email') or '',
            'website': data.get('website') or data.get('partner_website') or '',
            'vat': data.get('vat') or data.get('partner_vat') or '',
        }
        if 'mobile' in self.env['res.partner']._fields:
            vals['mobile'] = data.get('mobile') or data.get('partner_mobile') or ''
        return vals

    @api.model
    def _get_or_create_offline_partner(self, offline_partner_id, data=None):
        """Synchronize offline customers and sale orders with Odoo."""
        data = data or {'id': offline_partner_id}
        vals = self._prepare_offline_partner_vals(data)
        search_domain = []
        if vals.get('email'):
            search_domain = [('email', '=', vals['email'])]
        elif vals.get('phone'):
            search_domain = [('phone', '=', vals['phone'])]
        elif vals.get('mobile'):
            search_domain = [('mobile', '=', vals['mobile'])]
        elif vals.get('name') and vals.get('street'):
            search_domain = [
                ('name', '=', vals['name']),
                ('street', '=', vals['street']),
                ('city', '=', vals.get('city') or False),
                ('zip', '=', vals.get('zip') or False),
            ]
        if search_domain:
            partner = self.env['res.partner'].search(search_domain, limit=1)
            if partner:
                return partner

        return self.env['res.partner'].create(vals)

    @api.model
    def create_from_offline(self, orders_data, partners_data=None):
        """ Create sale orders and partners from offline data JSON """
        _logger.info("OFFLINE_SALE Sync: %s orders, %s partners", len(orders_data), len(partners_data or []))

        results = {'orders': [], 'partners': []}
        partner_id_map = {}

        # 1. Create Partners First
        if partners_data:
            for p_info in partners_data:
                try:
                    with self.env.cr.savepoint():
                        offline_partner_id = p_info.get('id')
                        if not offline_partner_id:
                            continue
                        new_p = self._get_or_create_offline_partner(offline_partner_id, p_info)
                        partner_id_map[offline_partner_id] = new_p.id
                        results['partners'].append({'offline_id': offline_partner_id, 'id': new_p.id})
                except OFFLINE_SYNC_ERRORS as e:
                    _logger.error("Failed to create offline partner: %s", e)
                    results['partners'].append({'offline_id': p_info.get('id'), 'error': str(e)})

        # 2. Process Orders
        for data in orders_data:
            try:
                with self.env.cr.savepoint():
                    uid = data.get('uid')
                    if not uid:
                        continue

                    # 2.a Loaded backend order: register payment against existing SO
                    backend_id = data.get('backend_order_id')
                    if backend_id:
                        order = self.browse(int(backend_id)).exists()
                        if not order:
                            results['orders'].append({'uid': uid, 'status': 'error', 'message': 'Backend order not found'})
                            continue
                        if data.get('state') == 'confirmed' and order.state in ('draft', 'sent'):
                            order.action_confirm()
                        self._process_offline_invoice_payment(order, data)
                        self._post_offline_backend_note(order, data)
                        results['orders'].append({
                            'uid': uid,
                            'name': order.name,
                            'id': order.id,
                            'status': 'paid_existing',
                            'state': order.state,
                        })
                        continue

                    target_state = data.get('state', 'draft')  # 'draft' or 'confirmed'
                    existing = self.search([('offline_uid', '=', uid)], limit=1)

                    # Get partner (either existing Odoo ID or Offline ID we just created)
                    partner_id = data.get('partner_id')
                    original_partner_id = partner_id
                    if isinstance(partner_id, str) and partner_id.startswith('OFF-'):
                        partner_id = partner_id_map.get(partner_id)
                        if not partner_id:
                            partner_err = next(
                                (p.get('error') for p in results['partners'] if p.get('offline_id') == original_partner_id),
                                None,
                            )
                            if partner_err:
                                results['orders'].append({'uid': uid, 'status': 'error', 'message': f"Partner creation failed: {partner_err}"})
                                continue
                            partner = self._get_or_create_offline_partner(original_partner_id, data)
                            partner_id = partner.id

                    if not partner_id:
                        results['orders'].append({'uid': uid, 'status': 'error', 'message': 'Missing Partner Selection'})
                        continue

                    order_vals = {
                        'partner_id': int(partner_id),
                        'offline_uid': uid,
                        'payment_term_id': int(data.get('payment_term_id')) if data.get('payment_term_id') else False,
                        'order_line': [],
                    }

                    lines_vals = []
                    for line in data.get('lines', []):
                        line_vals = {
                            'product_id': int(line.get('product_id')),
                            'product_uom_qty': float(line.get('qty', 1)),
                            'price_unit': float(line.get('price_unit', 0)),
                            'discount': float(line.get('discount', 0)),
                        }
                        if line.get('tax_ids'):
                            line_vals['tax_id'] = [Command.set([int(tid) for tid in line.get('tax_ids')])]
                        lines_vals.append((0, 0, line_vals))
                    order_vals['order_line'] = lines_vals

                    if existing:
                        if existing.state == 'draft':
                            existing.order_line.unlink()
                            existing.write(order_vals)
                            if target_state == 'confirmed':
                                existing.action_confirm()
                                self._process_offline_invoice_payment(existing, data)
                            self._post_offline_backend_note(existing, data)
                            results['orders'].append({'uid': uid, 'name': existing.name, 'id': existing.id, 'status': 'updated', 'state': existing.state})
                        else:
                            if target_state == 'confirmed':
                                self._process_offline_invoice_payment(existing, data)
                            self._post_offline_backend_note(existing, data)
                            results['orders'].append({'uid': uid, 'name': existing.name, 'id': existing.id, 'status': 'existing', 'state': existing.state})
                        continue

                    new_order = self.create(order_vals)
                    if target_state == 'confirmed':
                        new_order.action_confirm()
                        self._process_offline_invoice_payment(new_order, data)
                    self._post_offline_backend_note(new_order, data)

                    results['orders'].append({
                        'uid': uid,
                        'name': new_order.name,
                        'id': new_order.id,
                        'status': 'created',
                        'state': new_order.state,
                    })

            except OFFLINE_SYNC_ERRORS as e:
                _logger.error("OFFLINE_SALE sync error: %s", e)
                results['orders'].append({'uid': data.get('uid'), 'status': 'error', 'message': str(e)})

        return results

    def _post_offline_backend_note(self, order, data):
        """ Post the offline-captured backend note to the order's chatter. """
        note = (data.get('backend_note') or '').strip()
        if not note:
            return
        body = Markup("<p><strong>%s</strong></p>%s") % (
            self.env._("Offline Backend Note"), plaintext2html(note))
        order.message_post(body=body, subject=self.env._("Offline Backend Note"))

    def _create_offline_invoice_from_ordered_qty(self):
        """Create an invoice using Odoo 18's _create_invoices() mechanism.

        Products configured with Delivered Quantities invoicing policy are
        handled by temporarily marking lines as fully delivered so the standard
        invoicing flow picks them up — then reverting if needed.
        """
        self.ensure_one()

        # For "delivery" policy products: set qty_delivered = ordered qty so
        # the standard invoice engine sees them as invoiceable.
        lines_to_revert = []
        for line in self.order_line.filtered(
            lambda so_line: not so_line.display_type
            and not so_line.is_downpayment
            and so_line.product_id.invoice_policy == 'delivery'
            and so_line.qty_delivered < so_line.product_uom_qty,
        ):
            lines_to_revert.append((line, line.qty_delivered))
            line.qty_delivered = line.product_uom_qty

        try:
            # Odoo 18 standard invoicing — respects invoice_policy correctly now
            # that qty_delivered is set. Returns account.move recordset.
            invoices = self._create_invoices(final=False)
        except UserError:
            # Revert qty_delivered changes on failure before re-raising
            for line, original_qty in lines_to_revert:
                line.qty_delivered = original_qty
            raise

        # We do NOT revert qty_delivered — the offline terminal is a
        # pay-now/take-now flow so the delivered quantity should stay.
        if invoices:
            return invoices[0]
        return self.env['account.move']

    def _process_offline_invoice_payment(self, order, data):
        """Create invoice (or reuse the existing pending one) and register
        the offline payment against it.

        For partial payments, the registered account.payment is created only
        for the amount actually tendered. The account.move keeps the unpaid
        balance as amount_residual and its payment_state becomes 'partial'.
        """
        # 1. Locate or create the invoice
        invoice = order.invoice_ids.filtered(
            lambda m: m.move_type == 'out_invoice'
            and m.state != 'cancel'
            and m.payment_state not in ('paid', 'in_payment', 'reversed'),
        )[:1]

        if not invoice:
            invoice = order._create_offline_invoice_from_ordered_qty()
            if not invoice:
                raise UserError(self.env._(
                    "No invoiceable lines found for offline payment on %s",
                    order.display_name))

        if invoice.state == 'draft':
            invoice.action_post()

        # 2. Determine the amount to register
        raw_paid = float(data.get('amount_paid') or 0.0)
        amount_to_pay = max(0.0, min(raw_paid, invoice.amount_residual))

        if amount_to_pay <= 0:
            _logger.info(
                "Offline invoice %s posted with no payment registered "
                "(amount_due=%s remains as balance).",
                invoice.name, invoice.amount_total,
            )
            return

        # 3. Register payment via account.payment.register (Odoo 18 standard)
        journal = self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash')),
            ('company_id', '=', order.company_id.id),
        ], limit=1)

        if not journal:
            raise UserError(self.env._(
                "No bank/cash journal found for company %s",
                order.company_id.display_name))

        payment_register = self.env['account.payment.register'].with_context(
            active_model='account.move',
            active_ids=invoice.ids,
        ).create({
            'amount': amount_to_pay,
            'journal_id': journal.id,
            'payment_date': fields.Date.context_today(self),
        })
        payment_register._create_payments()

        if amount_to_pay < invoice.amount_total:
            _logger.info(
                "Offline partial payment registered for %s: paid=%s, balance=%s",
                invoice.name, amount_to_pay, invoice.amount_total - amount_to_pay,
            )

    @api.model
    def get_pending_sale_orders(self):
        """Return sale orders that still have an unpaid (or uninvoiced) balance.

        Odoo 18 compatibility notes
        ---------------------------
        * ``date_order`` is False on some draft orders — always guard it before
          calling ``.strftime()``.
        * Use a tighter domain so the search returns a manageable set without
          pulling every order in the database.
        """
        # Fetch only orders that are not cancelled and not yet fully invoiced.
        # invoice_status values: 'upselling', 'invoiced', 'to invoice', 'nothing'
        domain = [
            ('state', 'not in', ('cancel',)),
            ('invoice_status', '!=', 'nothing'),
        ]
        self.check_access('read')
        orders = self.search(domain, order='date_order desc', limit=200)
        result = []
        for order in orders:
            invoices = order.invoice_ids.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state != 'cancel',
            )
            fully_paid = bool(invoices) and all(
                inv.payment_state in ('paid', 'in_payment', 'reversed')
                for inv in invoices
            )
            if fully_paid:
                continue

            residual = sum(invoices.mapped('amount_residual')) if invoices else order.amount_total

            # Guard against False date_order on draft orders
            date_str = ''
            if order.date_order:
                date_str = order.date_order.strftime('%Y-%m-%d %H:%M')

            lines = [{
                'product_id': line.product_id.id,
                'name': line.product_id.display_name or line.name or '',
                'qty': line.product_uom_qty or 0.0,
                'price_unit': line.price_unit or 0.0,
                'discount': line.discount or 0.0,
                'tax_ids': line.tax_id.ids,
            } for line in order.order_line if line.product_id]

            result.append({
                'id': order.id,
                'name': order.name or '',
                'date': date_str,
                'state': order.state,
                'invoice_status': order.invoice_status,
                'partner_id': order.partner_id.id if order.partner_id else False,
                'partner_name': order.partner_id.name or '',
                'partner_city': order.partner_id.city or '',
                'partner_zip': order.partner_id.zip or '',
                'amount_untaxed': order.amount_untaxed,
                'amount_tax': order.amount_tax,
                'amount_total': order.amount_total,
                'amount_residual': residual,
                'payment_term_id': order.payment_term_id.id if order.payment_term_id else False,
                'lines': lines,
            })
        return result

    @api.model
    def get_offline_data(self):
        """Return the data cached by the offline terminal.

        Every search runs with the access rights of the current user, so the
        terminal only receives records the user is allowed to read, and each
        search is bounded by ``OFFLINE_DATA_LIMIT``.
        """
        self.check_access('create')
        products = self.env['product.product'].search_read(
            [('sale_ok', '=', True)],
            ['id', 'display_name', 'lst_price', 'barcode', 'default_code', 'categ_id', 'taxes_id'],
            limit=OFFLINE_DATA_LIMIT,
        )
        partners = self.env['res.partner'].search_read(
            [('type', '!=', 'private')],
            ['id', 'name', 'email', 'phone', 'barcode', 'street', 'city', 'zip', 'country_id'],
            limit=OFFLINE_DATA_LIMIT,
        )
        categories = self.env['product.category'].search_read(
            [], ['id', 'name'], limit=OFFLINE_DATA_LIMIT)

        company = self.env.company
        company_info = {
            'name': company.name,
            'street': company.street,
            'city': company.city,
            'zip': company.zip,
            'country': company.country_id.name,
            'phone': company.phone,
            'vat': company.vat,
        }

        payment_terms = self.env['account.payment.term'].search_read(
            [], ['id', 'name'], limit=OFFLINE_DATA_LIMIT)

        taxes = self.env['account.tax'].search_read(
            [('type_tax_use', '=', 'sale'), ('company_id', 'parent_of', company.id)],
            ['id', 'name', 'amount', 'price_include', 'include_base_amount', 'amount_type'],
            limit=OFFLINE_DATA_LIMIT,
        )

        return {
            'products': products,
            'partners': partners,
            'categories': categories,
            'company': company_info,
            'user_name': self.env.user.name,
            'employees': self._get_offline_employees(),
            'payment_terms': payment_terms,
            'taxes': taxes,
        }

    @api.model
    def _get_offline_employees(self):
        """Return the employees that can log in to the terminal.

        The PIN itself never leaves the server: only a ``has_pin`` flag is
        sent, and the PIN is checked by ``verify_offline_employee_pin``.
        """
        if 'hr.employee' not in self.env:
            return []
        employee_model = self.env['hr.employee']
        try:
            employee_model.check_access('read')
        except AccessError:
            return []
        employees = employee_model.search(
            [('company_id', 'in', self.env.companies.ids)], limit=OFFLINE_DATA_LIMIT)
        pins = {emp.id: bool(emp.pin) for emp in employees.sudo()}
        return [{
            'id': emp.id,
            'name': emp.name,
            'job_title': emp.job_title or '',
            'has_pin': pins[emp.id],
        } for emp in employees]

    @api.model
    def verify_offline_employee_pin(self, employee_id, pin):
        """Check the PIN typed on the terminal for the given employee."""
        if 'hr.employee' not in self.env:
            return False
        employee = self.env['hr.employee'].browse(int(employee_id)).exists()
        if not employee:
            return False
        employee.check_access('read')
        employee_pin = employee.sudo().pin
        return not employee_pin or employee_pin == str(pin or '')

    @api.model
    def send_offline_receipt_mail(self, uid, email, subject=None, body=None):
        """Email the receipt of a synchronized offline order.

        The PDF is the standard quotation/order report rendered on the
        server, and the message is posted on the order chatter with the
        rights of the current user, who must be allowed to edit the order.
        """
        sale_order = self.search([('offline_uid', '=', uid)], limit=1)
        if not sale_order:
            raise UserError(self.env._("The order %s is not synchronized yet.", uid))
        sale_order.check_access('write')
        email = (email or '').strip()
        if not email:
            raise UserError(self.env._("Please enter an email address."))
        partner = sale_order.partner_id
        if partner.email_normalized != tools_email_normalize(email):
            partner = self.env['res.partner'].find_or_create(email)

        pdf_content, _report_type = self.env['ir.actions.report']._render_qweb_pdf(
            'sale.action_report_saleorder', sale_order.ids)
        attachment = self.env['ir.attachment'].create({
            'name': self.env._('Receipt_%s.pdf', uid),
            'type': 'binary',
            'raw': pdf_content,
            'res_model': 'sale.order',
            'res_id': sale_order.id,
            'mimetype': 'application/pdf',
        })
        if body:
            message_body = plaintext2html(body)
        else:
            message_body = Markup(self.env._(
                "<p>Dear Customer,</p><p>Please find attached your transaction "
                "receipt for order <strong>%s</strong>.</p>"
                "<p>Thank you for your business!</p>")) % sale_order.name
        sale_order.message_post(
            body=message_body,
            subject=subject or self.env._('Transaction Receipt - %s', sale_order.name),
            partner_ids=partner.ids,
            attachment_ids=attachment.ids,
            message_type='comment',
            subtype_xmlid='mail.mt_comment',
        )
        return True
