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
import psycopg2
import requests

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.http import Stream
from odoo.modules.registry import Registry
from odoo.tools.image import image_process


class IrAttachment(models.Model):
    """Extension of ir.attachment to support Google Drive storage and synchronization."""
    _inherit = 'ir.attachment'

    google_file_id = fields.Char(readonly=True)
    google_file_url = fields.Char(readonly=True)
    is_google_synced = fields.Boolean()
    google_last_sync = fields.Datetime()

    SYSTEM_MODELS = {
        'ir.ui.view', 'ir.asset', 'web.asset', 'ir.module.module', 'ir.model',
        'ir.model.fields', 'ir.cron', 'ir.act_window', 'ir.filters', 'ir.exports',
        'ir.rule', 'ir.ui.menu', 'ir.actions.actions', 'ir.actions.report',
        'ir.attachment', 'res.company', 'res.users', 'res.config.settings'
    }

    @api.model_create_multi
    def create(self, vals_list):
        if not (self.env.su or self.env.user.has_group('base.group_system')):
            for vals in vals_list:
                if 'google_file_id' in vals or 'google_file_url' in vals:
                    raise AccessError(self.env._("You are not allowed to set Google Drive file references directly."))
        attachments = super().create(vals_list)
        self._schedule_google_sync(attachments)
        return attachments

    def write(self, vals):
        if ('google_file_id' in vals or 'google_file_url' in vals) and not (
            self.env.su or self.env.user.has_group('base.group_system')
        ):
            raise AccessError(self.env._("You are not allowed to modify Google Drive file references directly."))
        res = super().write(vals)
        if "datas" in vals or "raw" in vals:
            self._schedule_google_sync(self)
        return res

    def _schedule_google_sync(self, attachments):
        """Schedule a post-commit Google Drive sync for eligible attachments."""
        if self._should_skip_google_sync():
            return

        eligible_ids = [
            attachment.id for attachment in attachments
            if attachment._is_eligible_for_google_sync()
        ]

        if not eligible_ids:
            return

        # Capture closure values
        attachment_ids = list(eligible_ids)
        dbname = self.env.cr.dbname

        def _deferred_sync():
            try:
                with Registry(dbname).cursor() as new_cr:
                    new_env = api.Environment(new_cr, SUPERUSER_ID, context={})
                    account = new_env["google.drive.account"].search(
                        [("state", "=", "connected")], limit=1
                    )
                    if not account:
                        return
                    recs = new_env["ir.attachment"].browse(attachment_ids)
                    for rec in recs.exists():
                        try:
                            if not rec.google_file_id and not rec.is_google_synced:
                                rec.with_context(no_google_upload=True)._sync_to_google_drive()
                        except (UserError, requests.exceptions.RequestException):
                            continue
            except (
                UserError,
                AccessError,
                requests.exceptions.RequestException,
                psycopg2.Error,
                OSError,
                ValueError,
            ):
                return

        self.env.cr.postcommit.add(_deferred_sync)

    def _should_skip_google_sync(self):
        """Check if global context dictates skipping Google Drive synchronization."""
        ctx = self.env.context or {}
        if (
            ctx.get("no_google_upload")
            or ctx.get("install_mode")
            or ctx.get("import_compat")
            or ctx.get("module")
            or ctx.get("tracking_disable")
            or ctx.get("test_queue_job")
            or ctx.get("init")
            or ctx.get("update_custom_views")
        ):
            return True
        return False

    def _is_eligible_for_google_sync(self):
        """Check whether an individual attachment is eligible for Google Drive synchronization."""
        self.ensure_one()
        if self.res_field:
            return False
        if self.google_file_id or self.is_google_synced:
            return False
        if self.type == 'url' or self.url:
            return False
        if self.res_model in self.SYSTEM_MODELS:
            return False
        if self.name:
            name_lower = self.name.lower()
            if (
                name_lower.startswith('/web/') or
                name_lower.startswith('/web_') or
                name_lower.endswith(('.js', '.css', '.scss', '.xml', '.po', '.mo', '.less'))
            ):
                return False
        if self.public and not self.res_model:
            return False
        return True

    def _get_google_account(self, raise_if_not_found=True):
        """Find an active connected Google Drive account."""
        account = self.env["google.drive.account"].sudo().search(
            [("state", "=", "connected")], limit=1
        )
        if not account:
            account = self.env["google.drive.account"].sudo().search(
                [("refresh_token", "!=", False)], limit=1
            )
            if account:
                try:
                    headers = account._get_headers(raise_on_error=False)
                    if headers:
                        account.write({"state": "connected"})
                    else:
                        account = False
                except requests.exceptions.RequestException:
                    account = False
        if not account and raise_if_not_found:
            raise UserError(self.env._("No active Google Drive account is connected."))
        return account

    def _sync_to_google_drive(self):
        """Upload the attachment binary and update Drive metadata."""
        self.ensure_one()
        if self.google_file_id or self.res_field:
            return
        try:
            account = self._get_google_account(raise_if_not_found=False)
            if not account or account.state != 'connected':
                return
            google_file = self._upload_to_google_drive()
            if not google_file:
                return
            self._update_attachment(google_file)
            self._create_google_attachment(google_file)
            if account and not account.keep_local_copy:
                self._remove_local_binary()
        except requests.exceptions.RequestException:
            return

    def _update_attachment(self, google_file):
        """Update attachment record fields with the uploaded Google Drive file details."""
        raw_size = google_file.get("size")
        try:
            file_size = int(raw_size) if raw_size is not None else (self.file_size or 0)
        except (ValueError, TypeError):
            file_size = self.file_size or 0

        self.sudo().with_context(no_google_upload=True).write({
            "google_file_id": google_file.get("id"),
            "google_file_url": google_file.get("webViewLink"),
            "is_google_synced": True,
            "google_last_sync": fields.Datetime.now(),
            "file_size": file_size,
        })

    def _create_google_attachment(self, google_file):
        """Create or update the corresponding google.drive.attachment record and fetch its thumbnail."""
        google_attachment_model = self.env["google.drive.attachment"].sudo()
        record = google_attachment_model.search([
            ("attachment_id", "=", self.id)
        ], limit=1)

        thumbnail_binary = False
        file_id = google_file.get("id")
        mime_type = google_file.get("mimeType", "") or self.mimetype or ""

        if (self.mimetype and self.mimetype.startswith("image/")) or (mime_type and mime_type.startswith("image/")):
            raw_bytes = self.raw or False
            if raw_bytes:
                try:
                    resized_bytes = image_process(raw_bytes, size=(256, 256))
                    if resized_bytes:
                        thumbnail_binary = base64.b64encode(resized_bytes).decode('utf-8')
                except (ValueError, TypeError, OSError):
                    try:
                        thumbnail_binary = base64.b64encode(raw_bytes).decode('utf-8')
                    except (binascii.Error, ValueError, TypeError):
                        thumbnail_binary = False

        if not thumbnail_binary and file_id:
            try:
                account = self._get_google_account(raise_if_not_found=False)
                if account:
                    headers = account._get_headers(raise_on_error=False)
                    if headers and mime_type.startswith("image/"):
                        thumb_resp = requests.get(
                            f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media",
                            headers=headers,
                            timeout=30,
                        )
                        if thumb_resp.status_code == 200 and thumb_resp.content:
                            try:
                                resized_bytes = image_process(thumb_resp.content, size=(256, 256))
                                thumbnail_binary = base64.b64encode(resized_bytes).decode('utf-8')
                            except (ValueError, TypeError, OSError):
                                thumbnail_binary = base64.b64encode(thumb_resp.content).decode("utf-8")
                    elif headers:
                        thumb_resp = requests.get(
                            f"https://www.googleapis.com/drive/v3/files/{file_id}",
                            params={"fields": "thumbnailLink"},
                            headers=headers,
                            timeout=15,
                        )
                        if thumb_resp.status_code == 200:
                            tlink = thumb_resp.json().get("thumbnailLink", "")
                            if tlink:
                                tlink = tlink.rsplit("=s", 1)[0] + "=s400"
                                if google_attachment_model._is_valid_thumbnail_url(tlink):
                                    img_resp = requests.get(
                                        tlink,
                                        headers=headers,
                                        timeout=15,
                                        allow_redirects=False,
                                    )
                                    if img_resp.status_code == 200 and img_resp.content:
                                        thumbnail_binary = base64.b64encode(img_resp.content).decode("utf-8")
            except requests.exceptions.RequestException:
                thumbnail_binary = False

        vals = {
            "attachment_id": self.id,
            "google_file_id": google_file.get("id"),
            "google_file_url": google_file.get("webViewLink"),
            "state": "synced",
            "thumbnail_url": google_file.get("thumbnailLink", ""),
            "thumbnail_data": thumbnail_binary,
        }
        if record:
            record.write(vals)
        else:
            google_attachment_model.create(vals)

    def _upload_to_google_drive(self):
        """Upload raw binary data to Google Drive via multipart POST."""
        self.ensure_one()
        file_content = self.raw
        if not file_content:
            return False
        try:
            account = self._get_google_account(raise_if_not_found=False)
            if not account or account.state != 'connected':
                return False

            headers = account._get_headers(raise_on_error=False)
            if not headers:
                return False
            headers = headers.copy()
            headers.pop("Content-Type", None)

            file_name = self.name or "file.png"
            mimetype = self.mimetype or "application/octet-stream"
            if file_name.lower().endswith('.png') and mimetype in (
                "application/octet-stream", "application/x-download", False
            ):
                mimetype = "image/png"

            metadata = {
                "name": file_name,
            }
            if account.drive_folder_id:
                metadata["parents"] = [account.drive_folder_id]

            files = {
                "metadata": (
                    None,
                    json.dumps(metadata),
                    "application/json",
                ),
                "file": (
                    file_name,
                    file_content,
                    mimetype,
                ),
            }
            response = requests.post(
                "https://www.googleapis.com/upload/drive/v3/files?"
                "uploadType=multipart"
                "&fields=id,name,mimeType,webViewLink,size,modifiedTime,thumbnailLink",
                headers=headers,
                files=files,
                timeout=60,
            )
            if response.status_code != 200:
                return False
            return response.json()
        except requests.exceptions.RequestException:
            return False

    def action_download_from_google(self):
        """Manually download the file binary from Google Drive back into Odoo and trigger a browser download."""
        self.ensure_one()
        if not self.google_file_id:
            return
        account = self._get_google_account(raise_if_not_found=False)
        if not account:
            return
        binary_data = account.download_file(self.google_file_id)
        self.sudo().with_context(no_google_upload=True).write({
            "datas": base64.b64encode(binary_data).decode("utf-8"),
        })
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self.id}?download=true',
            'target': 'self',
        }

    def _remove_local_binary(self):
        """Clear local binary data when the file is safely stored on Google Drive."""
        self.ensure_one()
        self.sudo().with_context(no_google_upload=True).write({
            "datas": False,
        })

    def action_upload_to_google(self):
        """Manual action to upload attachments to Google Drive."""
        for attachment in self:
            if attachment.google_file_id or attachment.res_field:
                continue
            google_file = attachment._upload_to_google_drive()
            if not google_file:
                continue
            attachment._update_attachment(google_file)
            attachment._create_google_attachment(google_file)
            account = attachment._get_google_account(raise_if_not_found=False)
            if account and not account.keep_local_copy:
                attachment._remove_local_binary()

    def action_open_google_drive(self):
        """Redirect to Google Drive web URL."""
        self.ensure_one()
        if not self.google_file_url:
            raise UserError(self.env._("No Google Drive URL found for this attachment."))
        return {
            "type": "ir.actions.act_url",
            "url": self.google_file_url,
            "target": "new",
        }

    def _to_http_stream(self):
        """Stream file content dynamically from Google Drive if the local binary has been removed."""
        self.ensure_one()
        if self.google_file_id and not self.store_fname and not self.db_datas:
            self.check_access('read')
            google_att = self.env['google.drive.attachment'].sudo().search([
                ('attachment_id', '=', self.id),
                ('google_file_id', '=', self.google_file_id),
                ('state', '=', 'synced'),
            ], limit=1)
            if not google_att:
                return super()._to_http_stream()
            account = self.env["google.drive.account"].sudo().search(
                [("state", "=", "connected")], limit=1
            )
            if account:
                try:
                    binary_data = account.download_file(self.google_file_id)
                    if binary_data:
                        stream = Stream(
                            mimetype=self.mimetype,
                            download_name=self.name,
                            etag=self.checksum,
                            public=self.public,
                        )
                        stream.type = 'data'
                        stream.data = binary_data
                        stream.last_modified = self.write_date
                        stream.size = len(binary_data)
                        return stream
                except requests.exceptions.RequestException:
                    return super()._to_http_stream()
        return super()._to_http_stream()
