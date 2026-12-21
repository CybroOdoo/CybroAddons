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
import base64
from urllib.parse import urlencode

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request


class FreightOptionsPage(http.Controller):
    """The page the customer opens from the e-mail: the priced options, pick one, send it back."""

    def _picking(self, picking_id, token):
        picking = request.env['stock.picking'].sudo().browse(picking_id).exists()
        if not picking or not picking.is_freight or not picking._freight_options_check_token(token):
            return None
        return picking

    @http.route('/freight/options/<int:picking_id>/<token>', type='http', auth='public', website=True, sitemap=False)
    def freight_options(self, picking_id, token, error=None, **kw):
        """Show the customer the priced shipping options and let them choose one."""
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        state = picking._freight_options_page_state()
        options = picking._freight_option_cards() if state == 'open' else []
        return request.render('freight_management_system.options_page', {
            'shipment': picking.with_context(lang=picking.owner_id.lang or request.env.lang),
            'token': token,
            'state': state,
            'options': options,
            'chosen': picking.freight_chosen_option or (
                f'q{picking.freight_chosen_quote_id.id}' if picking.freight_chosen_quote_id else ''),
            'docs_data': picking.freight_docs_data,
            'docs_link': picking._freight_docs_link() if picking.freight_docs_data else False,
            'done': kw.get('done'),
            'error': error,
        })

    @http.route('/freight/options/<int:picking_id>/<token>/choose', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def freight_options_choose(self, picking_id, token, quote_id=None, name='', note='', **kw):
        """Record the option the customer chose and send them back to the page."""
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        base = f'/freight/options/{picking_id}/{token}'
        try:
            picking.action_freight_customer_choose(quote_id or '', name, note)
        except (UserError, ValueError) as error:
            message = error.args[0] if error.args else _("Choose one of the options.")
            return request.redirect(f"{base}?{urlencode({'error': message})}")
        return request.redirect(f"{base}?done=1")

    # ------------------------------------------------------------------
    # documents: the customer uploads what we asked for
    # ------------------------------------------------------------------
    @http.route('/freight/docs/<int:picking_id>/<token>', type='http', auth='public', website=True, sitemap=False)
    def freight_docs(self, picking_id, token, error=None, **kw):
        """Show the customer the documents we need, their status and the upload forms."""
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        rows = picking._freight_portal_docs()
        return request.render('freight_management_system.docs_page', {
            'shipment': picking.with_context(lang=picking.owner_id.lang or request.env.lang),
            'token': token,
            'rows': rows,
            'due': (picking.freight_docs_data or {}).get('due'),
            'declaration': picking.freight_is_hazardous,
            'options_link': picking._freight_options_link() if picking._freight_option_cards() and
            picking._freight_options_page_state() == 'open' else False,
            'closed': picking.state == 'cancel',
            'done': kw.get('done'),
            'error': error,
        })

    @http.route('/freight/docs/<int:picking_id>/<token>/upload', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def freight_docs_upload(self, picking_id, token, kind='', document=None, **kw):
        """Receive a document uploaded by the customer on the documents page."""
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        base = f'/freight/docs/{picking_id}/{token}'
        if document is None or not getattr(document, 'filename', ''):
            return request.redirect(f"{base}?{urlencode({'error': _('Choose a file to upload.')})}")
        try:
            data = base64.b64encode(document.read()).decode()
            picking.action_freight_customer_upload(kind, document.filename, data)
        except UserError as error:
            return request.redirect(f"{base}?{urlencode({'error': error.args[0]})}")
        return request.redirect(f"{base}?done=upload")

    @http.route('/freight/docs/<int:picking_id>/<token>/declare', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def freight_docs_declare(self, picking_id, token, signer='', cert='', cert_expiry='', declaration_date='', **kw):
        """Save the signer details of the dangerous goods declaration typed by the customer."""
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        base = f'/freight/docs/{picking_id}/{token}'
        try:
            picking.action_freight_customer_declare(signer, cert, cert_expiry, declaration_date)
        except (UserError, ValueError) as error:
            message = error.args[0] if error.args else _("Check the dates.")
            return request.redirect(f"{base}?{urlencode({'error': message})}")
        return request.redirect(f"{base}?done=declare")

    # ------------------------------------------------------------------
    # the new dates: the customer accepts them or asks to cancel
    # ------------------------------------------------------------------
    @http.route('/freight/dates/<int:picking_id>/<token>', type='http', auth='public', website=True, sitemap=False)
    def freight_dates(self, picking_id, token, error=None, **kw):
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        return request.render('freight_management_system.dates_page', {
            'shipment': picking.with_context(lang=picking.owner_id.lang or request.env.lang),
            'token': token, 'can_cancel': picking._freight_customer_can_cancel(),
            'done': kw.get('done'), 'error': error,
        })

    @http.route('/freight/dates/<int:picking_id>/<token>/accept', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def freight_dates_accept(self, picking_id, token, **kw):
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        base = f'/freight/dates/{picking_id}/{token}'
        try:
            picking.action_freight_dates_accept()
        except UserError as error:
            return request.redirect(f"{base}?{urlencode({'error': error.args[0]})}")
        return request.redirect(f"{base}?done=accepted")

    @http.route('/freight/dates/<int:picking_id>/<token>/cancel', type='http', auth='public', website=True,
                methods=['POST'], sitemap=False)
    def freight_dates_cancel(self, picking_id, token, reason='', **kw):
        picking = self._picking(picking_id, token)
        if not picking:
            return request.not_found()
        base = f'/freight/dates/{picking_id}/{token}'
        try:
            picking.action_freight_request_cancellation(reason)
        except UserError as error:
            return request.redirect(f"{base}?{urlencode({'error': error.args[0]})}")
        return request.redirect(f"{base}?done=cancel")
