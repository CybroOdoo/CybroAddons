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

from urllib.parse import urlparse

from odoo import api, fields, models

_ALLOWED_THUMBNAIL_HOSTS = ('drive.google.com', 'googleusercontent.com')


class GoogleDriveAttachment(models.Model):
    """Model tracking Google Drive attachment sync status and thumbnails."""
    _name = 'google.drive.attachment'
    _description = 'Google Drive Attachment'
    _rec_name = 'attachment_id'

    attachment_id = fields.Many2one(
        comodel_name='ir.attachment',
        ondelete='cascade',
    )
    google_file_id = fields.Char()
    google_file_url = fields.Char()
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("synced", "Synced"),
            ("failed", "Failed"),
        ],
        default="pending",
    )
    thumbnail_url = fields.Char(groups="base.group_system")
    thumbnail_data = fields.Binary(attachment=True, groups="base.group_system")

    @api.model
    def _is_valid_thumbnail_url(self, url):
        """Return True only when url is an HTTPS Google Drive thumbnail link."""
        if not url or not isinstance(url, str):
            return False
        parsed = urlparse(url)
        if parsed.scheme != 'https' or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        is_google_host = any(
            host == allowed or host.endswith(f'.{allowed}')
            for allowed in _ALLOWED_THUMBNAIL_HOSTS
        )
        if not is_google_host:
            return False
        query_lower = (parsed.query or '').lower()
        if 'alt=media' in query_lower or 'export=download' in query_lower:
            return False
        return True

    def action_download_from_google(self):
        """Download the file content from Google Drive and trigger a browser file download."""
        self.ensure_one()
        if not self.google_file_id or not self.attachment_id:
            return False
        return self.attachment_id.action_download_from_google()
