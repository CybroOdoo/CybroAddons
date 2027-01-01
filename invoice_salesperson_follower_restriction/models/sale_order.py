# -*- coding: utf-8 -*-
###############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
###############################################################################
from odoo import models


class SaleOrder(models.Model):
    """Inherit sale.order to restrict salesperson from invoice followers."""
    _inherit = "sale.order"

    def _is_salesperson_follower_restriction_enabled(self):
        """Return True when the restriction setting is enabled."""
        param = self.env['ir.config_parameter'].sudo().search([
            ('key', '=',
             'invoice_salesperson_follower_restriction.enable_restriction'),
        ], limit=1)
        return str(param.value or '').strip().lower() in ('true', '1')

    def _create_invoices(self, *args, **kwargs):
        """Override to remove salesperson from invoice followers if different
        from the sales order creator when restriction setting is enabled."""
        invoices = super()._create_invoices(*args, **kwargs)

        if not self._is_salesperson_follower_restriction_enabled():
            return invoices

        for order in self:
            if (
                order.user_id
                and order.create_uid
                and order.user_id != order.create_uid
            ):
                partner = order.user_id.partner_id

                order_invoices = invoices.filtered(
                    lambda inv, o=order: o in inv.line_ids.sale_line_ids.order_id
                    or (inv.invoice_origin and o.name in inv.invoice_origin)
                )

                for invoice in order_invoices:
                    invoice.sudo().message_unsubscribe(partner_ids=partner.ids)

        return invoices
