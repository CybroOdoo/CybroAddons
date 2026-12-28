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
from odoo import api, models


class ResUsers(models.Model):
    """Extend users with post-migration cleanup helper for home actions."""

    _inherit = 'res.users'

    @api.model
    def _clear_legacy_customer_home_action(self):
        """Clear legacy Customers home action so default Textile app opens."""
        customer_action = self.env.ref(
            'textile_base.textile_customer_action',
            raise_if_not_found=False,
        )
        if customer_action:
            self.sudo().search([
                ('action_id', '=', customer_action.id),
            ]).write({'action_id': False})
