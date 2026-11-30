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
from dateutil.relativedelta import relativedelta
from odoo import api, fields, models


class WarrantyClaim(models.Model):
    """
    Manage warranty claims for products purchased via sale orders.
    Enables tracking of claim status and product expiry information.
    """
    _name = 'warranty.claim'
    _rec_name = "sale_order_id"
    _description = 'Warranty Claim'

    customer_id = fields.Many2one(
        'res.partner', string='Customer Name', required=True,
        help="The customer who is making the warranty claim.")
    sale_order_id = fields.Many2one(
        'sale.order',
        help="The original sale order associated with the claim.")
    product_id = fields.Many2one(
        'product.product', required=True,
        help="The specific product for which the warranty is being claimed.")
    user_id = fields.Many2one(
        'res.users', default=lambda self: self.env.user,
        help="The user responsible for managing this warranty claim.")
    state = fields.Selection(
        [('draft', 'Draft'), ('approved', 'Approved'),
         ('rejected', 'Rejected')], string="Status", default='draft',
        help="The current status of the warranty claim.")
    description = fields.Text(
        help="Description or details about the warranty claim issue.")
    product_expiry_date = fields.Date(
        compute='_compute_product_expiry_date',
        store=True,
        readonly=True,
        help="The expiry date of the product's warranty based on the sale order.")

    @api.depends('sale_order_id', 'product_id', 'sale_order_id.date_order')
    def _compute_product_expiry_date(self):
        """Compute warranty expiry date per order rather than modifying the
        shared product template."""
        for record in self:
            expiry = False
            order = record.sale_order_id.sudo()
            product = record.product_id.sudo()
            if order and product and product.warranty_duration:
                date_order = order.date_order or fields.Datetime.now()
                expiry = (date_order + relativedelta(
                    months=product.warranty_duration)).date()
            elif product and product.warranty_expiry:
                expiry = product.warranty_expiry
            record.product_expiry_date = expiry

    def action_approve_claim(self):
        """ Approve the warranty claim. """
        self.state = 'approved'

    def action_reject_claim(self):
        """ Reject the warranty claim. """
        self.state = 'rejected'
