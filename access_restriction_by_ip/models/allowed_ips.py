# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Swaraj R (odoo@cybrosys.com)
#
#    This program is free software: you can modify
#    it under the terms of the GNU Affero General Public License (AGPL) as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
################################################################################
from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import ValidationError

from .res_users import normalize_ip


class AllowedIPs(models.Model):
    """Class for the model allowed_ips. Contains fields for record users and
    their Allowed IPs."""
    _name = 'allowed.ips'
    _description = "Allowed IPs"

    user_ip_id = fields.Many2one('res.users', string='User',
                                 help='User associated with the allowed IP')
    ip_address = fields.Char(string='Allowed IP', help='The allowed IP address'
                                                       ' for the User.')

    @api.constrains('ip_address')
    def _check_ip_address(self):
        """Reject values that are not a single IPv4 or IPv6 address."""
        for record in self:
            if record.ip_address and not normalize_ip(record.ip_address):
                raise ValidationError(self.env._(
                    "'%s' is not a valid IP address.", record.ip_address))

    @api.constrains('user_ip_id', 'ip_address')
    def _check_not_own_ip(self):
        """Nobody, the IP configurator included, configures their own IPs."""
        # by uid: constraints run in sudo mode, which keeps the acting user
        if self.env.uid != SUPERUSER_ID and self.env.uid in self.user_ip_id.ids:
            raise ValidationError(self.env._(
                'You cannot configure allowed IP addresses for yourself.'))
