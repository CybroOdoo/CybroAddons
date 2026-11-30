# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

import base64
import binascii
import json
import requests
from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import Controller, request, Response
from odoo.tools import consteq


class GoogleDriveController(Controller):
    """HTTP controller for handling the OAuth callback and thumbnail proxying."""

    @http.route('/google_drive/oauth/callback', type='http', auth='user')
    def oauth_callback(self, code=None, state=None, error=None, **kwargs):
        """OAuth 2.0 redirect callback endpoint.

        Receives an authorization code from the Google OAuth 2.0 authorization server
        and exchanges it for access and refresh tokens.
        """
        if not request.env.user.has_group('base.group_system'):
            raise Forbidden()

        if error:
            return request.make_response(f"OAuth Error: {error}")
        if not code:
            return request.make_response("Authorization code is missing.")
        if not state:
            return request.make_response("State parameter is missing.")

        try:
            state_data = json.loads(state)
            account_id = int(state_data.get('id', 0))
            csrf_token = state_data.get('csrf_token')
        except (ValueError, TypeError, json.JSONDecodeError):
            return request.make_response("Invalid state parameter.")

        account = request.env["google.drive.account"].browse(account_id)
        if not account.exists():
            return request.make_response("Invalid Google Drive account record ID.")

        if not csrf_token or not consteq(csrf_token, account._get_csrf_token()):
            raise Forbidden()

        try:
            account.exchange_authorization_code(code)
        except (UserError, requests.exceptions.RequestException) as e:
            return request.make_response(f"Token exchange error: {e}")

        return request.redirect(f"/odoo/google.drive.account/{account.id}")

    @http.route('/google_drive/thumbnail/<int:record_id>', type='http', auth='user')
    def google_drive_thumbnail(self, record_id, **kwargs):
        """Server-side proxy for safely streaming Google Drive file thumbnails.

        Serves stored local thumbnail binary data or proxies an allowed thumbnail URL
        to the user's browser session with caching headers.
        """
        record = request.env['google.drive.attachment'].browse(record_id).exists()
        if not record:
            return request.not_found()

        try:
            record.check_access('read')
            if record.attachment_id:
                record.attachment_id.check_access('read')
        except AccessError:
            raise Forbidden()

        if record.thumbnail_data:
            try:
                raw_data = base64.b64decode(record.thumbnail_data)
            except (binascii.Error, ValueError):
                raw_data = False
            if raw_data:
                return Response(
                    raw_data,
                    status=200,
                    content_type='image/png',
                    headers={'Cache-Control': 'private, max-age=3600'}
                )

        if record.thumbnail_url and record._is_valid_thumbnail_url(record.thumbnail_url):
            try:
                resp = requests.get(
                    record.thumbnail_url,
                    timeout=15,
                    allow_redirects=False,
                )
            except requests.exceptions.RequestException:
                resp = None
            if resp is not None:
                raw_ct = (
                    resp.headers.get('Content-Type', 'image/jpeg')
                    if hasattr(resp.headers, 'get')
                    else 'image/jpeg'
                )
                content_type = (
                    raw_ct.split(';', 1)[0].strip().lower()
                    if isinstance(raw_ct, str)
                    else 'image/jpeg'
                )
                if resp.status_code == 200 and resp.content and content_type.startswith('image/'):
                    return Response(
                        resp.content,
                        status=200,
                        content_type=content_type,
                        headers={'Cache-Control': 'private, max-age=3600'}
                    )

        placeholder = base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII='
        )
        return Response(placeholder, status=200, content_type='image/png')
