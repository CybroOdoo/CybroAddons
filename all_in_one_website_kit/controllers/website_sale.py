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
import logging

from odoo import http
from odoo.http import request

from odoo.addons.website_sale.controllers.main import WebsiteSale as WebsiteSaleBase

_logger = logging.getLogger(__name__)


class WebsiteSale(WebsiteSaleBase):

    @http.route(
        '/shop/barcodeproduct',
        type='jsonrpc',
        auth='public',
        website=True,
        methods=['GET', 'POST'],
    )
    def product_barcode(self, **kwargs):
        """Find a product using its barcode and return its website URL."""
        barcode = kwargs.get('last_code')

        if not barcode:
            return False

        product = request.env['product.product'].sudo().search(
            [('barcode', '=', barcode)],
            limit=1
        )

        if not product or not product.product_tmpl_id.website_published:
            return False

        return {
            'type': 'ir.actions.act_url',
            'url': '/shop/%s' % request.env['ir.http']._slug(
                product.product_tmpl_id
            ),
        }

    @http.route(
        ['/shop/<model("product.template"):product>'],
        type='http',
        auth='public',
        website=True,
    )
    def product(self, product, category='', search='', **kwargs):
        """Display product details with associated attachments."""

        response = super().product(
            product,
            category=category,
            search=search,
            **kwargs
        )

        if hasattr(response, 'qcontext'):
            attachments = request.env['ir.attachment'].sudo().search([
                ('res_model', '=', 'product.template'),
                ('res_id', '=', product.id),
            ], order='id')

            response.qcontext['attachments'] = attachments

        return response

    def _get_attribute_exclusion(
            self, product, reference_product=None):
        """Calculate excluded attribute combinations."""

        parent_combination = request.env[
            'product.template.attribute.value'
        ]

        if reference_product:
            parent_combination |= (
                reference_product.product_template_attribute_value_ids
            )

            no_variant_values = reference_product.env.context.get(
                'no_variant_attribute_values'
            )

            if no_variant_values:
                parent_combination |= no_variant_values

        return product._get_attribute_exclusions(parent_combination)

    @http.route(
        '/attachment/download',
        type='http',
        auth='public',
        website=True,
        methods=['GET'],
        csrf=False,
    )
    def download_attachment(self, attachment_id=None, **kwargs):
        """Download binary attachment or redirect to external URL."""

        try:
            attachment_id = int(attachment_id or 0)
        except (TypeError, ValueError):
            return request.redirect('/shop')

        if attachment_id <= 0:
            return request.redirect('/shop')

        attachment = request.env['ir.attachment'].sudo().browse(
            attachment_id
        ).exists()

        # Only serve attachments of published products; the route is public
        # and reads with sudo, so anything else must look non-existent.
        if not attachment or attachment.res_model != 'product.template':
            return request.redirect('/shop')
        product = request.env['product.template'].sudo().browse(
            attachment.res_id
        ).exists()
        if not product or not product.website_published:
            return request.redirect('/shop')

        # External URL attachment
        if attachment.type == 'url':
            if not attachment.url:
                return request.not_found()

            return request.redirect(
                attachment.url,
                local=False
            )

        # Binary attachment
        try:
            stream = request.env['ir.binary']._get_stream_from(
                attachment
            )
            stream.download_name = attachment.name

            return stream.get_response(as_attachment=True)

        except (FileNotFoundError, ValueError, OSError):
            _logger.exception(
                "Unable to download attachment ID %s",
                attachment_id
            )
            return request.not_found()
