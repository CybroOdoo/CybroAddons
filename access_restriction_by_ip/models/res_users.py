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
import contextlib
import ipaddress
import threading

from odoo import SUPERUSER_ID, api, fields, http, models
from odoo.exceptions import AccessDenied, AccessError, ValidationError
from odoo.http import request

# XML-RPC and /jsonrpc run the called method with ``request`` hidden (see
# odoo.http.dispatch_rpc), so the client address is kept aside for those calls.
_rpc_client = threading.local()
_borrow_request = http.borrow_request


@contextlib.contextmanager
def _borrow_request_keeping_ip():
    with _borrow_request() as borrowed:
        previous = getattr(_rpc_client, 'ip', None)
        # also used without any request, e.g. when a registry is (re)loaded
        if borrowed:
            _rpc_client.ip = borrowed.httprequest.remote_addr
        try:
            yield borrowed
        finally:
            _rpc_client.ip = previous


http.borrow_request = _borrow_request_keeping_ip


def normalize_ip(value):
    """Return the canonical form of an IP address, or None if it is invalid.
    IPv4-mapped IPv6 addresses are returned as IPv4."""
    try:
        address = ipaddress.ip_address((value or '').strip())
    except ValueError:
        return None
    return str(getattr(address, 'ipv4_mapped', None) or address)


class ResUsersInherit(models.Model):
    """Inherited res_users for adding new field allowed ip_ids and restricting
    authentication to those addresses"""
    _inherit = 'res.users'

    allowed_ip_ids = fields.One2many('allowed.ips', 'user_ip_id',
                                     string='IP Address',
                                     groups='access_restriction_by_ip.group_ip_configurator',
                                     help="Allowed ip addresses for the user.")
    is_ip_configurator = fields.Boolean(
        compute='_compute_is_ip_configurator', compute_sudo=True,
        help="The IP configurator can log in from any IP address.")

    @api.depends('group_ids')
    def _compute_is_ip_configurator(self):
        holders = self._ip_configurators()
        for user in self:
            user.is_ip_configurator = user._origin in holders

    # There is always exactly one IP configurator, who is a system
    # administrator. Giving the group to another user moves it.

    @api.model
    def _ip_configurators(self):
        group = self.env.ref(
            'access_restriction_by_ip.group_ip_configurator',
            raise_if_not_found=False)
        if not group:
            return self.browse()
        users = group.sudo().with_context(active_test=False).user_ids
        return users.filtered(lambda user: user.id != SUPERUSER_ID).sudo(False)

    @api.model
    def _is_valid_ip_configurator(self, user):
        user = user.sudo()
        return user.active and user.has_group('base.group_system')

    @api.model
    def _check_ip_configurator(self, previous, was_valid):
        """To call after a change of users or groups, with the configurator as
        it was before the change."""
        current = self._ip_configurators()
        added = current - previous
        if added:
            if not (self.env.su or self.env.user.has_group('base.group_system')):
                raise AccessError(self.env._(
                    'Only a system administrator can give the IP Configurator '
                    'group.'))
            if len(added) > 1:
                raise ValidationError(self.env._(
                    'There can be only one IP Configurator.'))
            if current - added:
                (current - added).sudo().with_context(
                    ip_configurator_move=True).write({'group_ids': [(3, self.env.ref(
                        'access_restriction_by_ip.group_ip_configurator').id)]})
            current = added
        if previous and not current:
            raise ValidationError(self.env._(
                'There must always be one IP Configurator. Give the group to '
                'another system administrator instead of removing it.'))
        if current and (added or was_valid) and not all(
                self._is_valid_ip_configurator(user) for user in current):
            raise ValidationError(self.env._(
                'The IP Configurator must be an active system administrator.'))

    @api.model_create_multi
    def create(self, vals_list):
        previous = self._ip_configurators()
        was_valid = all(map(self._is_valid_ip_configurator, previous))
        users = super().create(vals_list)
        self._check_ip_configurator(previous, was_valid)
        return users

    def write(self, vals):
        if self.env.context.get('ip_configurator_move') or not {
                'group_ids', 'active'} & set(vals):
            return super().write(vals)
        previous = self._ip_configurators()
        was_valid = all(map(self._is_valid_ip_configurator, previous))
        res = super().write(vals)
        self._check_ip_configurator(previous, was_valid)
        return res

    def unlink(self):
        if self & self._ip_configurators():
            raise ValidationError(self.env._(
                'The IP Configurator cannot be deleted. Give the group to '
                'another system administrator first.'))
        return super().unlink()

    def copy_data(self, default=None):
        """A duplicated user must not take over the configurator group."""
        vals_list = super().copy_data(default=default)
        group = self.env.ref('access_restriction_by_ip.group_ip_configurator')
        for user, vals in zip(self, vals_list):
            if group in user.group_ids:
                vals['group_ids'] = [(6, 0, (user.group_ids - group).ids)]
        return vals_list

    @api.model
    def _is_ip_allowed(self, uid, remote_addr=None):
        """Whether the user may be used from the client IP of the current
        request. The IP configurator and users without any allowed IP are not
        restricted."""
        # remote_addr is the client's address (behind a reverse proxy it
        # requires proxy_mode to be enabled)
        if remote_addr is None:
            remote_addr = (request.httprequest.remote_addr if request
                           else getattr(_rpc_client, 'ip', None))
        if remote_addr is None:
            # cron, shell, ...: there is no client address to check
            return True
        lines = self.env['allowed.ips'].sudo().search(
            [('user_ip_id', '=', uid)])
        if not lines or uid in self._ip_configurators().ids:
            # the configurator cannot be locked out: nobody else could fix it
            return True
        client_ip = normalize_ip(remote_addr)
        return client_ip is not None and client_ip in {
            normalize_ip(line.ip_address) for line in lines}

    @api.model
    def _check_allowed_ip(self, uid):
        """Raise AccessDenied if the client IP is not allowed for the user."""
        if not self._is_ip_allowed(uid):
            raise AccessDenied(self.env._('Not allowed to login from this IP.'))

    def _login(self, credential, user_agent_env):
        """Covers every login (password, passkey, OAuth, LDAP, signup, XML-RPC
        authenticate). Checked after the credentials, so that the restriction
        is not disclosed to someone who does not know them."""
        auth_info = super()._login(credential, user_agent_env)
        self._check_allowed_ip(auth_info['uid'])
        return auth_info

    @api.model
    def _check_uid_passwd(self, uid, passwd):
        """Covers RPC calls made with a password or an API key. The parent is
        cached, so the IP is checked here, on every call."""
        super()._check_uid_passwd(uid, passwd)
        self._check_allowed_ip(uid)
