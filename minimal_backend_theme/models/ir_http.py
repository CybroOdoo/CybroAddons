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
from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def color_scheme(self):
        """Dark or light backend, from the shared Dark Mode option (Settings >
        Backend Theme, or Quick settings in the top bar). "dark" makes the web
        client load web.assets_web_dark, which carries this theme's dark
        palette."""
        if self.env['res.config.settings']._minimal_theme_get_settings()['dark_mode']:
            return 'dark'
        return 'light'

    def session_info(self):
        info = super().session_info()
        if self.env.user._is_internal():
            settings = self.env['res.config.settings']._minimal_theme_get_settings()
            settings['pinned_menu_ids'] = self.env['minimal_backend_theme.menu_pin'].get_pinned_menu_ids()
            info['minimal_backend_theme'] = settings
        return info
