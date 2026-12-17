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
from odoo import http, fields
from odoo.http import request
from odoo.addons.website.controllers import main


class Home(main.Home):

    @http.route(
        '/sale_return',
        type='http',
        methods=['POST'],
        auth='public',
        website=True,
        csrf=False
    )
    def sale_return(self, **kwargs):
        """Controller to create a sale return request."""

        # Validate required parameters.
        try:
            product_id = int(kwargs.get('product', 0))
            order_id = int(kwargs.get('order_id', 0))
            quantity = float(kwargs.get('qty', 0))
        except (ValueError, TypeError):
            return request.redirect('/shop')

        if product_id <= 0 or order_id <= 0 or quantity <= 0:
            return request.redirect('/shop')

        # Fetch existing records.
        product = request.env['product.product'].sudo().browse(
            product_id
        ).exists()

        order = request.env['sale.order'].sudo().browse(
            order_id
        ).exists()

        if not product or not order:
            return request.not_found()

        # Ensure the product belongs to the selected sale order.
        order_line = order.order_line.filtered(
            lambda line: line.product_id.id == product.id
        )

        if not order_line:
            return request.redirect('/shop')

        # Validate the requested quantity.
        if quantity > sum(order_line.mapped('product_uom_qty')):
            return request.redirect('/shop')

        # Find related stock pickings.
        stock_picks = request.env['stock.picking'].sudo().search([
            ('origin', '=', order.name),
            ('state', '=', 'done'),
        ])

        moves = stock_picks.mapped('move_ids').filtered(
            lambda move: (
                move.product_id.id == product.id
                and move.state == 'done'
                and move.quantity > 0
            )
        )

        if not moves:
            return request.redirect('/my/request-thank-you')

        # Prepare return values.
        values = {
            'partner_id': order.partner_id.id,
            'order_id': order.id,
            'product_id': product.id,
            'quantity': quantity,
            'reason': kwargs.get('reason', ''),
            'user_id': request.env.uid,
            'create_date': fields.Datetime.now(),
            'state': 'draft',
        }

        # Create return request.
        ret_order = request.env['sale.return'].sudo().create(values)

        # Link the return request to the related picking.
        picking = moves.sorted(
            key=lambda move: move.quantity,
            reverse=True
        )[0].picking_id

        picking.sudo().write({
            'return_order_id': ret_order.id,
            'return_order_picking': False,
        })

        return request.redirect('/my/request-thank-you')

    @http.route(
        '/my/request-thank-you',
        website=True,
        page=True,
        auth='public',
        csrf=False
    )
    def maintenance_request_thanks(self, **kwargs):
        """Display successful return request page."""

        return request.render(
            'all_in_one_website_kit.customers_request_thank_page'
        )
