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
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """Inherit to add a field to enable website pre-loader."""
    _inherit = 'res.config.settings'

    enable_website_pre_loader = fields.Boolean(
        string='Website Pre-Loader',
        help="Enable Website pre-loader")
    loader_style = fields.Selection([('bean_eater', 'Bean Eater'),
                                     ('cube', 'Cube'),
                                     ('disk', 'Disk'),
                                     ('dual', 'Dual'),
                                     ('gear', 'Gear'),
                                     ('infinity', 'Infinity'),
                                     ('pulse', 'Pulse'),
                                     ('ripple', 'Ripple'),
                                     ('spinner', 'Spinner')
                                     ],
                                    config_parameter='website_pre_loader_style.loader_style',
                                    default='dual', string="Loader Style",
                                    help="Website pre-loader loading style")

    @api.model
    def get_values(self):
        """Read the enable_website_pre_loader value from ir.config_parameter.

        The parameter is stored as '1' (enabled) or '0' (disabled) so that
        set_param never receives Python False (which would delete the record
        and cause get_param to return the default 'True' on the next read).
        """
        res = super().get_values()
        param = self.env['ir.config_parameter'].sudo().get_param(
            'website_pre_loader_style.enable_website_pre_loader', '1')
        res['enable_website_pre_loader'] = bool(
            param and str(param).lower() not in ('0', 'false', 'none')
        )
        return res

    def set_values(self):
        """Write enable_website_pre_loader to ir.config_parameter as '1'/'0'.

        Using '1'/'0' instead of True/False avoids the behaviour where
        set_param(key, False) deletes the parameter record and the next
        get_param(key, 'True') falsely reports enabled=True.
        """
        super().set_values()
        value = '1' if self.enable_website_pre_loader else '0'
        self.env['ir.config_parameter'].sudo().set_param(
            'website_pre_loader_style.enable_website_pre_loader', value)
