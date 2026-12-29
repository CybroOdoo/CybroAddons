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
from odoo import _
from odoo.exceptions import UserError

from . import models


def pre_init_hook(env):
    """Prevent installing this Community theme when Odoo Enterprise is installed."""
    web_enterprise = env['ir.module.module'].sudo().search([
        ('name', '=', 'web_enterprise'),
        ('state', 'in', ('installed', 'to install', 'to upgrade')),
    ], limit=1)
    if web_enterprise:
        raise UserError(_(
            "Minimal Backend Theme is for Odoo Community Edition only and "
            "cannot be installed on Odoo Enterprise."
        ))
