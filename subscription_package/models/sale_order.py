# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class SaleOrder(models.Model):
    """ This class is used to inherit sale order"""
    _inherit = 'sale.order'

    subscription_count = fields.Integer(string='Subscriptions',
                                        compute='_compute_subscription_count',
                                        help='Subscriptions count')
    is_subscription = fields.Boolean(string='Is Subscription', default=False,
                                     help='Is subscription')
    subscription_id = fields.Many2one('subscription.package',
                                      string='Subscription',
                                      help='Choose the subscription')
    originated_subscription_ids = fields.One2many(
        'subscription.package', 'sale_order_id', string='Originated Subscriptions')
    sub_reference = fields.Char(string="Sub Reference Code", store=True,
                                compute="_compute_reference_code",
                                help='Subscription Reference Code')

    @api.model_create_multi
    def create(self, vals_list):
        """ It displays subscription in sale order """
        for vals in vals_list:
            if vals.get('subscription_id'):
                vals['is_subscription'] = True
        return super().create(vals_list)

    @api.depends('subscription_id.reference_code')
    def _compute_reference_code(self):
        """ It displays subscription reference code """
        for order in self:
            order.sub_reference = order.subscription_id.reference_code or False

    def action_confirm(self):
        """Create subscriptions for new sales and activate linked renewals."""
        result = super().action_confirm()
        packages = self.env['subscription.package']
        for order in self.filtered(lambda order: order.state == 'sale'):
            if order.subscription_id:
                stage = self.env['subscription.package.stage'].search(
                    [('category', '=', 'progress')], limit=1)
                order.subscription_id.write({
                    'stage_id': stage.id,
                    'is_to_renew': False,
                    'start_date': fields.Date.today(),
                })
            elif not order.subscription_count:
                for line in order.order_line.filtered('product_id.is_subscription'):
                    packages.create({
                        'sale_order_id': order.id,
                        'start_date': fields.Date.today(),
                        'stage_id': self.env.ref('subscription_package.draft_stage').id,
                        'partner_id': order.partner_id.id,
                        'plan_id': line.product_id.subscription_plan_id.id,
                        'product_line_ids': [fields.Command.create({
                            'product_id': line.product_id.id,
                            'product_qty': line.product_uom_qty,
                            'unit_price': line.price_unit,
                        })],
                    })
        return result

    def _subscription_domain(self):
        self.ensure_one()
        return ['|', ('sale_order_id', '=', self.id), ('id', '=', self.subscription_id.id)]

    @api.depends('subscription_id', 'originated_subscription_ids')
    def _compute_subscription_count(self):
        """ The compute function for the count of
        subscriptions associated with the sale order. """
        for order in self:
            order.subscription_count = self.env[
                'subscription.package'].sudo().search_count(
                order._subscription_domain())

    def button_subscription(self):
        """Open the subscription packages associated with the sale order."""
        return {
            'name': 'Subscription',
            'domain': self._subscription_domain(),
            'res_model': 'subscription.package',
            'view_mode': 'list,form',
            'type': 'ir.actions.act_window',
            'context': {
                "create": False
            }
        }
