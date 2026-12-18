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
from odoo.http import request


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def color_scheme(self):
        # In Enterprise (web_enterprise), explicit user preference ('light' or
        # 'dark' on res.users.settings) takes precedence; when it is 'system'
        # or absent (Community), respect the top bar toggle's cookie.
        if (
            self.env.user
            and not self.env.user._is_public()
            and 'color_scheme' in self.env['res.users.settings']._fields
        ):
            user_scheme = self.env.user.res_users_settings_id.color_scheme
            if user_scheme in ('light', 'dark'):
                return user_scheme
        cookie_scheme = request.httprequest.cookies.get('color_scheme') if request else None
        if cookie_scheme in ('light', 'dark'):
            return cookie_scheme
        return super().color_scheme()
