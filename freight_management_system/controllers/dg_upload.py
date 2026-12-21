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
from odoo import _, fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.freight_dg_upload import MAX_PUBLIC_UPLOAD

PAGE_LIMIT = (60, 600)      # page views per address in 10 minutes
UPLOAD_LIMIT = (10, 600)    # sends per address in 10 minutes
BAD_TOKEN_LIMIT = (20, 600)  # wrong links per address in 10 minutes


class FreightDgUpload(http.Controller):
    """The page where a customer sends the papers of their dangerous goods, with the secure link only."""

    def _ip(self):
        return request.httprequest.remote_addr or 'unknown'

    def _limited(self, bucket, limit):
        return not request.env['freight.upload.hit']._allow(f"{bucket}:{self._ip()}", *limit)

    def _contact(self, company):
        return {'name': company.name, 'email': company.email or '', 'phone': company.phone or ''}

    def _page(self, link, template='freight_management_system.dg_upload_page', status=200, **values):
        picking = link.picking_id.sudo()
        company = picking.company_id
        values.update({
            'company': company, 'contact': self._contact(company), 'link': link, 'reference': picking.name,
            'cargo': link._cargo_summary(), 'papers': link._page_papers(), 'max_mb': MAX_PUBLIC_UPLOAD // 1048576})
        return request.render(template, values, status=status)

    def _closed(self, name, status=200):
        company = request.env.company.sudo()
        return request.render('freight_management_system.dg_upload_closed', {
            'company': company, 'contact': self._contact(company), 'reason': name}, status=status)

    def _link(self, token):
        """The link of a token, or a refusal page: ``(link, response)``."""
        link = request.env['freight.dg.upload.link']._from_token(token)
        if not link:
            if self._limited('badtoken', BAD_TOKEN_LIMIT):
                return None, request.make_response("Too many requests", status=429, headers=[('Retry-After', '600')])
            return None, self._closed('invalid', 404)
        return link, None

    @http.route('/upload/<string:token>', type='http', auth='public', website=True, sitemap=False, methods=['GET'])
    def dg_upload(self, token, **kw):
        if self._limited('page', PAGE_LIMIT):
            return request.make_response("Too many requests", status=429, headers=[('Retry-After', '600')])
        link, response = self._link(token)
        if response:
            return response
        link.sudo().last_access = fields.Datetime.now()
        if link.state != 'active':
            return self._closed(link.state)
        return self._page(link, token=token, done=False, error=False)

    @http.route('/upload/<string:token>/submit', type='http', auth='public', website=True, sitemap=False,
                methods=['POST'])
    def dg_upload_submit(self, token, **kw):
        if self._limited('upload', UPLOAD_LIMIT):
            return request.make_response("Too many requests", status=429, headers=[('Retry-After', '600')])
        link, response = self._link(token)
        if response:
            return response
        if link.state != 'active':
            return self._closed(link.state)
        files = {}
        try:
            for paper in link.sudo().paper_ids:
                upload = request.httprequest.files.get(f'file_{paper.id}')
                if upload is None or not upload.filename:
                    continue
                raw = upload.stream.read(MAX_PUBLIC_UPLOAD + 1)  # never read more than the limit allows
                files[paper.id] = (upload.filename, raw)
            if not files:
                raise UserError(_("Choose a file to send."))
            link._receive(files)
        except UserError as error:
            return self._page(link, token=token, done=False, error=error.args[0], status=400)
        return request.render('freight_management_system.dg_upload_done', {
            'company': link.picking_id.sudo().company_id, 'reference': link.picking_id.sudo().name,
            'contact': self._contact(link.picking_id.sudo().company_id)})
