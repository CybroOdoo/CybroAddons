################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.info)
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
################################################################################
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import float_is_zero, float_round


class PosOrder(models.Model):
    """
    This class extends the 'pos.order' model to introduce additional
    functionality related to partial payments and order management in the
    Point of Sale (POS) system.

    It adds fields and methods for tracking partial payments, computing due
    amounts, and marking orders as paid. The class also includes a method to
    search for partial orders based on specified criteria.

    """
    _inherit = 'pos.order'

    is_partial_payment = fields.Boolean(default=False,
                                        help="Flag indicating whether this POS "
                                             "order is a partial payment.")
    due_amount = fields.Float(string="Amount Due",
                              compute='_compute_due_amount',
                              store=True,
                              help="The amount remaining to be paid for this "
                                   "POS order.")

    @api.depends(
        'amount_total',
        'amount_paid',
        'account_move',
        'account_move.amount_residual',
        'account_move.state',
        'account_move.payment_state',
    )
    def _compute_due_amount(self):
        """
        Compute the due amount for the POS order.

        If a single customer invoice is linked to the POS order, take the paid
        amount from the posted invoice instead of only the POS payment records.
        """
        for order in self:
            paid_amount = order.amount_paid
            invoice = order.account_move
            if invoice and order.is_singly_invoiced and invoice.state == 'posted':
                sign = -1 if invoice.move_type == 'out_refund' else 1
                invoice_paid = sign * (invoice.amount_total - invoice.amount_residual)
                paid_amount = invoice_paid
                order.amount_paid = invoice_paid
            order.due_amount = order.amount_total - paid_amount

    def _prepare_invoice_extra_line_commands(self, payments=None):
        """Add an open receivable payment_term line for the unpaid balance on partial payment orders."""
        commands = super()._prepare_invoice_extra_line_commands(payments=payments)
        payments = payments or []
        for order in self:
            if not order.is_partial_payment:
                continue
            paid_amount = sum(pm['metadata']['amount'] for pm in payments)
            remaining_amount = order.currency_id.round(order.amount_total - paid_amount)
            if order.currency_id.is_zero(remaining_amount):
                continue
            partner = order.partner_id
            accounting_partner = (
                self.env['res.partner']._find_accounting_partner(partner)
                if partner
                else False
            )
            destination_account = (
                accounting_partner.with_company(order.company_id).property_account_receivable_id
                if accounting_partner
                else order.session_id._get_receivable_account()
            )
            commands.append(Command.create({
                'display_type': 'payment_term',
                'name': _('Partial Payment Due'),
                'account_id': destination_account.id,
                'partner_id': partner.id if partner else None,
                'date_maturity': fields.Date.context_today(order),
                'amount_currency': remaining_amount,
            }))
        return commands

    def _generate_pos_order_invoice(self):
        """Ensure partial-payment orders sync paid and due amounts after invoice reconciliation."""
        invoice = super()._generate_pos_order_invoice()
        partial_orders = self.filtered('is_partial_payment')
        if partial_orders:
            partial_orders._compute_due_amount()
        return invoice

    def _order_fields(self, ui_order):
        """
        Prepare the dictionary of order fields used to create a POS order
        from the order data sent by the user interface (UI).
        """
        result = super()._order_fields(ui_order)
        result['is_partial_payment'] = ui_order.get('is_partial_payment')
        return result

    def action_pos_order_paid(self):
        """
        Mark the POS order as paid. Orders on a configuration that allows
        partial payments are marked as paid even when they are only partially
        paid.
        """
        self.ensure_one()
        # TODO: add support for mix of cash and non-cash payments when both cash_rounding and only_round_cash_method are True
        if not self.config_id.cash_rounding \
                or (self.config_id.only_round_cash_method
                and not any(
            p.payment_method_id.type == 'cash' for p in self.payment_ids)):
            total = self.amount_total
        else:
            total = float_round(self.amount_total,
                                precision_rounding=self.config_id.rounding_method.rounding,
                                rounding_method=self.config_id.rounding_method.rounding_method)
        isPaid = float_is_zero(total - self.amount_paid,
                               precision_rounding=self.currency_id.rounding)

        if not isPaid and self.config_id.partial_payment:
            isPaid = True
        if not isPaid and not self.config_id.cash_rounding:
            raise UserError(_("Order %s is not fully paid.", self.name))
        if not isPaid and self.config_id.cash_rounding:
            currency = self.currency_id
            if self.config_id.rounding_method.rounding_method == "HALF-UP":
                maxDiff = currency.round(
                    self.config_id.rounding_method.rounding / 2)
            else:
                maxDiff = currency.round(
                    self.config_id.rounding_method.rounding)

            diff = currency.round(self.amount_total - self.amount_paid)
            if not abs(diff) <= maxDiff:
                raise UserError(_("Order %s is not fully paid.", self.name))
        self.write({'state': 'paid'})
        return True

    @api.model
    def search_partial_order_ids(self, config_id, domain, limit, offset):
        """Fetch the partial payment orders from the POS that match the given domain."""

        default_domain = [
            ('config_id', '=', config_id),
            ('is_partial_payment', '=', True),
            ('state', 'not in', ['draft', 'cancel']),
        ]

        real_domain = fields.Domain.AND([domain, default_domain])

        orders = self.search(real_domain, limit=limit, offset=offset, order='date_order DESC')
        totalCount = self.search_count(real_domain)

        return {
            'orders': [[order.id, order.write_date.isoformat()] for order in orders],
            'totalCount': totalCount,
        }
