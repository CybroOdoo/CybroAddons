# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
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
#############################################################################
"""Module."""
from odoo import http
from odoo.http import request


class WebsitePreLoaderStyle(http.Controller):
    """Public endpoints for website pre-loader assets."""

    @http.route('/website_pre_loader_style/loader_config', type='json',
                auth='public', website=True)
    def loader_config(self, **kw):
        """Return the current loader configuration.

        Reads the two ir.config_parameter values that control whether the
        custom pre-loader is active and which animation style to show.
        The route is public so that the frontend JS can call it without
        requiring a user session (e.g. on the website storefront).

        The 'enable_website_pre_loader' parameter is stored as '1' (enabled)
        or '0' (disabled). An absent key (default '1') is treated as enabled so
        the loader is shown before the user has ever saved the settings.

        Returns:
            dict: {'enabled': bool, 'loader_style': str}
        """
        sudo_param = request.env['ir.config_parameter'].sudo()
        raw_enabled = sudo_param.get_param(
            'website_pre_loader_style.enable_website_pre_loader', '1')
        loader_style = sudo_param.get_param(
            'website_pre_loader_style.loader_style', 'dual') or 'dual'
        enabled = bool(raw_enabled and str(raw_enabled).lower() not in ('0', 'false', 'none'))
        return {
            'enabled': enabled,
            'loader_style': loader_style,
        }
