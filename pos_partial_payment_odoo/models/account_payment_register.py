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
from odoo import models
from odoo.tools import float_is_zero


class AccountPaymentRegister(models.TransientModel):
    """
    Extends 'account.payment.register' to change the behavior of the Payment
    button.
    """
    _inherit = 'account.payment.register'

    def action_create_payments(self):
        """
        Override 'action_create_payments' to recompute partial payment amounts on
        linked POS orders and clear 'is_partial_payment' once fully settled.
        """
        invoices = self.line_ids.move_id
        res = super().action_create_payments()
        if invoices:
            orders = self.env['pos.order'].sudo().search([
                ('account_move', 'in', invoices.ids),
                ('is_partial_payment', '=', True),
            ])
            for order in orders:
                invoice = order.account_move
                order._compute_due_amount()
                if invoice.payment_state in ('paid', 'in_payment') or float_is_zero(
                    invoice.amount_residual, precision_rounding=order.currency_id.rounding,
                ):
                    order.write({'is_partial_payment': False})
        return res
