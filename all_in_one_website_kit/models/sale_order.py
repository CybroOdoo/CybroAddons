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
""" This module inherits sale order to add new fields. """
from odoo import fields, models


class SaleOrder(models.Model):
    """ Inherits sale order to add the fields comment and rating """
    _inherit = 'sale.order'

    comment = fields.Char(readonly=True,
                          help='The comment provided by the customer.')
    rating = fields.Selection([
        ('0', 'None'), ('1', 'Poor'), ('2', 'Too Bad'), ('3', 'Average Quality'),
        ('4', 'Nice'), ('5', 'Good')], readonly=True,
        help='The rating provided by the customer.')
    return_order_count = fields.Integer(compute="_compute_return_order_count",
                                        string='Return Orders')

    def _compute_return_order_count(self):
        """Compute the number of return orders."""
        SaleReturn = self.env['sale.return'].sudo()

        sale_return_groups = SaleReturn._read_group(
            [('order_id', 'in', self.ids)],
            ['order_id'],
            ['__count'],
        )

        counts = {}

        for order, count in sale_return_groups:
            if order:
                counts[order.id] = count

        for order in self:
            order.return_order_count = counts.get(order.id, 0)

    def action_open_returns(self):
        """This function returns an action that displays the sale return orders
           from sale order"""
        action = self.env['ir.actions.act_window']._for_xml_id(
            'all_in_one_website_kit.sale_return_action')
        action['domain'] = [('order_id', '=', self.id)]
        action['context'] = {'search_default_order': 1}
        return action
