# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AFFERO v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import release
from odoo.exceptions import UserError

from . import models
from . import wizard


def pre_init_hook(env):
    """Restrict installation on Odoo Enterprise Edition."""
    enterprise_module = env['ir.module.module'].sudo().search([
        ('name', '=', 'web_enterprise'),
        ('state', 'in', ('installed', 'to install', 'to upgrade')),
    ], limit=1)
    if enterprise_module or release.version_info[-1] == 'e':
        raise UserError(env._(
            "Odoo Rental Sales is intended for Odoo Community Edition only "
            "and cannot be installed on Odoo Enterprise. Please use Odoo's "
            "official Rental (sale_renting) module instead."
        ))
