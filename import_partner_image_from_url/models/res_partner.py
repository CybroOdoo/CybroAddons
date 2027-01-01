# -*- coding: utf-8 -*-
##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
import base64
import logging
import requests

from odoo import models, fields, api
from odoo.exceptions import UserError

try:
    from odoo.fields import BinaryValue
except ImportError:
    from odoo.orm.fields_binary import BinaryValue

_logger = logging.getLogger(__name__)

_FACTORY_NAMES = ("from_bytes", "from_raw", "from_content", "from_data")
_binary_factory = None


def _all_subclasses(cls):
    for sub in cls.__subclasses__():
        yield sub
        yield from _all_subclasses(sub)


def _binary_candidates(env):
    """Yield callables that may build a binary field value from raw bytes."""
    for name in _FACTORY_NAMES:
        factory = getattr(BinaryValue, name, None)
        if callable(factory):
            yield factory
    if env is not None:
        # the concrete class the ORM itself uses for binary values
        empty = env["res.partner"].new({}).image_1920
        cls = type(empty)
        if isinstance(empty, BinaryValue) and cls is not BinaryValue:
            for name in _FACTORY_NAMES:
                factory = getattr(cls, name, None)
                if callable(factory):
                    yield factory
            yield cls
    for sub in _all_subclasses(BinaryValue):
        yield sub


def make_binary_value(raw, env=None):
    """Build the value expected by binary fields (Odoo 20: a BinaryValue)
    from raw (not base64-encoded) bytes."""
    global _binary_factory
    if not raw:
        return False
    if _binary_factory is not None:
        return _binary_factory(raw)
    last_error = None
    for candidate in _binary_candidates(env):
        try:
            value = candidate(raw)
        except Exception as e:  # wrong signature / abstract class
            last_error = e
            continue
        if not isinstance(value, BinaryValue):
            continue
        try:
            same = binary_content(value) == raw
        except Exception:
            same = None  # content not introspectable, trust the constructor
        if same is False:
            continue
        _binary_factory = candidate
        return value
    raise TypeError("Cannot build a binary field value: %s" % last_error)


def binary_content(value):
    """Return the raw bytes held by a binary field value."""
    if not value:
        return b""
    if isinstance(value, (bytes, str)):
        # legacy base64-encoded payload
        return base64.b64decode(value)
    for attr in ("content", "data", "raw", "value", "bytes"):
        content = getattr(value, attr, None)
        if callable(content):
            try:
                content = content()
            except TypeError:
                continue
        if isinstance(content, bytes):
            return content
    for method in ("getvalue", "read", "to_bytes", "tobytes"):
        func = getattr(value, method, None)
        if callable(func):
            try:
                content = func()
            except TypeError:
                continue
            if isinstance(content, bytes):
                return content
    return bytes(value)


class ResPartner(models.Model):
    """Extend Contact model to support image synchronization from a URL."""
    _inherit = "res.partner"

    partner_image_url = fields.Char(string="Image URL", help="Provide a valid image URL. The image will be downloaded and "
             "stored in the contact's profile picture.")

    # ---------------------------------------------------------
    # Utility: Download image from URL
    # ---------------------------------------------------------
    def _download_image_from_url(self, url):
        """Download image from URL."""
        try:
            response = requests.get(url, timeout=10)

            if response.status_code != 200:
                raise UserError("Unable to download image from URL")

            content_type = response.headers.get("Content-Type")

            if not content_type or "image" not in content_type:
                raise UserError("URL does not contain a valid image")

            return base64.b64encode(response.content)

        except requests.exceptions.RequestException as e:
            _logger.error("Image download failed: %s", e)
            raise UserError("Image download failed")

    @api.model
    def _image_value_from_base64(self, data):
        """Wrap base64-encoded image data in a BinaryValue for binary fields."""
        if not data:
            return False
        return make_binary_value(base64.b64decode(data), self.env)

    # ---------------------------------------------------------
    # Onchange preview
    # ---------------------------------------------------------
    @api.onchange("partner_image_url")
    def _onchange_partner_image_url(self):
        """Preview image when URL changes"""

        if self.partner_image_url and self.partner_image_url.startswith(("http://", "https://")):
            try:
                self.image_1920 = self._image_value_from_base64(
                    self._download_image_from_url(self.partner_image_url))
            except Exception:
                self.image_1920 = False

    # ---------------------------------------------------------
    # Create
    # ---------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        """Create contacts and set image from URL."""
        records = super().create(vals_list)

        for record, vals in zip(records, vals_list):
            url = vals.get("partner_image_url")
            if url:
                try:
                    record.image_1920 = record._image_value_from_base64(
                        record._download_image_from_url(url))
                except UserError:
                    pass

        return records

    # ---------------------------------------------------------
    # Write
    # ---------------------------------------------------------
    def write(self, vals):
        """Update contact image when URL changes."""
        res = super().write(vals)

        if "partner_image_url" in vals:
            for rec in self:
                if rec.partner_image_url:
                    rec.image_1920 = rec._image_value_from_base64(
                        rec._download_image_from_url(rec.partner_image_url))
                else:
                    rec.image_1920 = False

        return res
