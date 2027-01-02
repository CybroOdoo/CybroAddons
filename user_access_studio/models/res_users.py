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
import secrets
import time

from odoo import api, fields, models
from odoo.exceptions import AccessDenied
from odoo.http import request

from ..client_address import client_address


class ResUsers(models.Model):
    """Apply the login rules of access profiles."""
    _inherit = 'res.users'

    access_studio_session = fields.Char(
        string="Latest Session", copy=False, readonly=True, groups='base.group_system',
        help="Technical: mark of the latest session of a user limited to one session.")
    access_studio_profile_ids = fields.Many2many(
        'access.studio.profile', 'access_studio_profile_user_rel', 'user_id', 'profile_id',
        string="Access Profiles", groups='user_access_studio.group_access_studio_manager')

    def write(self, vals):
        res = super().write(vals)
        if 'access_studio_profile_ids' in vals:
            self.env['access.studio.profile']._clear_rules()
        return res

    def _access_studio_login_rules(self):
        """Return the rules of this user, whatever the company currently selected."""
        self.ensure_one()
        user = self.sudo()
        return self.env['access.studio.profile'].sudo()._compile_rules(
            user.id, tuple(user.company_ids.ids), fields.Date.to_string(fields.Date.today()))

    def _access_studio_refusal(self):
        """Return why this user may not use the server now, or False."""
        rules = self._access_studio_login_rules()
        if not rules:
            return False
        if rules['block_login']:
            return self.env._("Your login is blocked. Please contact your administrator.")
        # an unknown address is refused too
        if rules['networks'] and not self.env['access.studio.profile']._is_allowed_ip(
                client_address() or '', rules['networks']):
            return self.env._("You cannot log in from this network. Please contact your administrator.")
        return False

    def _access_studio_session_refusal(self, session):
        """Return why an open session must be closed, or False."""
        if refusal := self._access_studio_refusal():
            return refusal
        rules = self._access_studio_login_rules()
        if not rules:
            return False
        if rules['single_session']:
            latest = self.sudo().access_studio_session
            if latest and session.get('access_studio_session') != latest:
                return self.env._("You logged in from another browser or device.")
        if rules['idle_minutes']:
            now = time.time()
            seen = session.get('access_studio_seen')
            if seen and now - seen > rules['idle_minutes'] * 60:
                return self.env._("You were logged out because you were inactive.")
            if not seen or now - seen > 20:
                session['access_studio_seen'] = now
        return False

    def _login(self, credential, user_agent_env):
        auth_info = super()._login(credential, user_agent_env)
        user = self.browse(auth_info['uid'])
        if refusal := user._access_studio_refusal():
            self.env['access.studio.log']._add(user=user, operation='login', description=refusal, handled=True)
            raise AccessDenied(refusal)
        return auth_info

    @api.model
    def _check_uid_passwd(self, uid, passwd):
        # the parent is cached: the profiles must be checked on every call
        res = super()._check_uid_passwd(uid, passwd)
        if refusal := self.browse(uid)._access_studio_refusal():
            raise AccessDenied(refusal)
        return res

    def _after_session_login(self):
        res = super()._after_session_login()
        if request and self._access_studio_login_rules().get('single_session'):
            mark = secrets.token_hex(16)
            request.session['access_studio_session'] = mark
            self.sudo().access_studio_session = mark
        return res
