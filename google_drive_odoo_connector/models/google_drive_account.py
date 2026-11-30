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

import json
from datetime import timedelta
from urllib.parse import urlencode
from dateutil.relativedelta import relativedelta
import requests

from odoo import fields, models, tools
from odoo.exceptions import UserError


class GoogleDriveAccount(models.Model):
    """Model representing Google Drive OAuth configuration and account credentials."""
    _name = 'google.drive.account'
    _description = 'Google Drive Account'

    name = fields.Char(required=True)
    state = fields.Selection(
        selection=[
            ('draft', 'Not Connected'),
            ('connected', 'Connected'),
            ('error', 'Error'),
        ],
        default='draft',
    )
    client_id = fields.Char(required=True)
    client_secret = fields.Char(required=True)
    refresh_token = fields.Text()
    access_token = fields.Text()
    token_expiry = fields.Datetime()
    drive_folder_id = fields.Char()
    keep_local_copy = fields.Boolean(
        help="If disabled, the attachment binary will be removed from Odoo "
             "after a successful upload to Google Drive."
    )

    def _get_csrf_token(self):
        """Generate an HMAC CSRF token to secure the OAuth redirect flow."""
        self.ensure_one()
        return tools.misc.hmac(
            env=self.env(su=True),
            scope="google_drive_oauth",
            message=("google.drive.account", self.id),
        )

    def _get_headers(self, raise_on_error=True):
        """Construct authorization headers, refreshing the token if expired."""
        self.ensure_one()
        now = fields.Datetime.now()
        if not self.access_token or not self.token_expiry or self.token_expiry <= now:
            refreshed = self._refresh_access_token(raise_on_error=raise_on_error)
            if not refreshed:
                return False
        if not self.access_token:
            if raise_on_error:
                raise UserError(self.env._("Google Drive access token is not available."))
            return False
        return {
            "Authorization": f"Bearer {self.access_token}"
        }

    def _get_redirect_uri(self):
        """Helper to construct the exact OAuth redirect URI, stripping trailing slashes."""
        self.ensure_one()
        base_url = (self.env["ir.config_parameter"].sudo().get_param("web.base.url") or "").rstrip("/")
        return f"{base_url}/google_drive/oauth/callback"

    def action_connect(self):
        """Initiate the OAuth authentication flow with Google."""
        self.ensure_one()
        redirect_uri = self._get_redirect_uri()
        state_payload = {
            "id": self.id,
            "csrf_token": self._get_csrf_token(),
        }
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/drive",
            "access_type": "offline",
            "prompt": "consent",
            "state": json.dumps(state_payload),
        }
        url = f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
        return {
            "type": "ir.actions.act_url",
            "url": url,
            "target": "self",
        }

    def exchange_authorization_code(self, code):
        """Exchange the authorization code for access and refresh tokens."""
        self.ensure_one()
        redirect_uri = self._get_redirect_uri()
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        response = requests.post(
            "https://oauth2.googleapis.com/token",
            data=payload,
            timeout=30,
        )
        if response.status_code != 200:
            raise UserError(self.env._("Failed to obtain tokens from Google: %s", response.text))

        token_data = response.json()
        expires_in = token_data.get("expires_in", 3600)
        expiry = fields.Datetime.now() + timedelta(seconds=expires_in - 60)

        self.write({
            "access_token": token_data.get("access_token"),
            "refresh_token": token_data.get("refresh_token") or self.refresh_token,
            "token_expiry": expiry,
            "state": "connected",
        })

    def _refresh_access_token(self, raise_on_error=True):
        """Refresh the existing access token using the saved refresh token."""
        self.ensure_one()
        if not self.refresh_token:
            if raise_on_error:
                raise UserError(self.env._("No refresh token available for Google Drive connection."))
            return False

        try:
            response = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": self.refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30,
            )
            data = response.json()
            if response.status_code != 200:
                if data.get("error") == "invalid_grant":
                    self.write({
                        "state": "error",
                        "access_token": False,
                    })
                    if raise_on_error:
                        raise UserError(self.env._(
                            "Google authorization has expired or was revoked.\n"
                            "Please reconnect your account."
                        ))
                    return False
                if raise_on_error:
                    raise UserError(self.env._("Failed to refresh access token: %s", response.text))
                return False

            expires_in = data.get("expires_in", 3600)
            self.write({
                "access_token": data.get("access_token"),
                "token_expiry": fields.Datetime.now() + relativedelta(seconds=expires_in - 60),
                "state": "connected",
            })
            return True
        except requests.exceptions.RequestException as e:
            if raise_on_error:
                raise UserError(self.env._("Failed to connect to Google token endpoint: %s", e))
            return False

    def action_test_connection(self):
        """Test API connection to Google Drive."""
        self.ensure_one()
        headers = self._get_headers()
        try:
            response = requests.get(
                "https://www.googleapis.com/drive/v3/files?pageSize=10",
                headers=headers,
                timeout=30,
            )
        except requests.exceptions.RequestException as e:
            raise UserError(self.env._("Connection failed: %s", str(e)))

        if response.status_code != 200:
            try:
                err_data = response.json()
                err_msg = err_data.get('error', {}).get('message', response.text)
            except (ValueError, json.JSONDecodeError):
                err_msg = response.text
            raise UserError(self.env._(
                "Google Drive API Error (%(status)s): %(message)s",
                status=response.status_code,
                message=err_msg,
            ))

        self.write({'state': 'connected'})

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Success'),
                'message': self.env._('Connection to Google Drive was successful.'),
                'type': 'success',
            }
        }

    def download_file(self, file_id):
        """Download raw binary content of a file from Google Drive."""
        self.ensure_one()
        headers = self._get_headers()
        response = requests.get(
            f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media",
            headers=headers,
            timeout=60,
        )
        response.raise_for_status()
        return response.content
