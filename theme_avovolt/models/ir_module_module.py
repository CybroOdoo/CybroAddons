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
# pylint: disable=import-error
"""Cleanup theme pages and menus when Avovolt is unloaded in Website Builder."""

from odoo import models
from ..hooks import cleanup_avovolt_website_records


class IrModuleModule(models.Model):  # pylint: disable=too-few-public-methods
    """Extend theme unloading to remove Avovolt website records."""

    _inherit = "ir.module.module"

    def _theme_unload(self, website):
        """Remove Avovolt pages and menus after standard theme cleanup."""
        result = super()._theme_unload(website)
        if self.filtered(lambda module: module.name == "theme_avovolt"):
            cleanup_avovolt_website_records(self.env, website)
        return result
