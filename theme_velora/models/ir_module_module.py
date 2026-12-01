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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import base64
import logging
from odoo import models
from odoo.tools import file_open

_logger = logging.getLogger(__name__)


class IrModuleModule(models.Model):
    """inherit ir.module.module to override _theme_load and _theme_unload"""
    _inherit = "ir.module.module"

    def _theme_load(self, website):
        """override _theme_load to set default theme logo when theme is applied to a website"""
        res = super()._theme_load(website)
        for module in self:
            if module.name == "theme_velora":
                try:
                    with file_open('theme_velora/static/src/images/logo.png', 'rb') as f:
                        website.logo = base64.b64encode(f.read()).decode('utf-8')
                        _logger.info('theme_velora: Set logo for website "%s" (id=%s)', website.name, website.id)
                except (OSError, IOError) as e:
                    _logger.error('theme_velora: Failed to set logo on theme load — %s', e)
        return res

    def _theme_unload(self, website):
        """override _theme_unload to remove menu items"""
        res = super()._theme_unload(website)
        for module in self:
            if module.name != "theme_velora":
                continue
            self.env["website.menu"].search([("url", "in", ["/bestsellers", "/collections", "/ourstory",]),]).unlink()
            self.env["ir.ui.view"].search([("key", "ilike", "theme_velora")]).unlink()
        return res
