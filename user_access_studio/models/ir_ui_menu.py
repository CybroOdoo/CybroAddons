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
from odoo import api, fields, models

from .access_studio_profile import MANAGER_GROUP, without_profiles


class IrUiMenu(models.Model):
    """Remove the menus hidden by access profiles.

    Odoo caches the visible menus per set of groups, so that cache must be
    filled without the profiles: they are applied on the result instead.
    """
    _inherit = 'ir.ui.menu'

    @api.model
    def _access_studio_hidden_menus(self):
        """Return the ids of the menus the current user must not see."""
        env = self.env
        rules = env['access.studio.profile']._get_rules()
        if not rules:
            return frozenset()
        return self.sudo()._access_studio_compile_menus(
            env.uid, tuple(env.companies.ids), fields.Date.to_string(fields.Date.today()), rules)

    @api.model
    @api.ormcache('uid', 'company_ids', 'today')
    def _access_studio_compile_menus(self, uid, company_ids, today, rules):
        unreadable = {model for model, operations in rules['denied'].items() if 'read' in operations}
        if not rules['menus'] and not unreadable:
            return frozenset()
        menus = self.with_context(active_test=False, lang=None)
        hidden = menus.search([('id', 'child_of', list(rules['menus']))]) if rules['menus'] else menus
        if unreadable:
            # the same kinds of action as Odoo checks for the standard access rights
            for action_type, field_name in (
                ('ir.actions.act_window', 'res_model'),
                ('ir.actions.report', 'model'),
                ('ir.actions.server', 'model_name'),
            ):
                actions = self.env[action_type].search([(field_name, 'in', list(unreadable))])
                hidden |= menus.search([('action', 'in', [f'{action_type},{id_}' for id_ in actions.ids])])
        if self.env['res.users'].browse(uid).has_group(MANAGER_GROUP):
            # an administrator must be able to correct a profile
            own = self.env.ref('user_access_studio.menu_access_studio_root', raise_if_not_found=False)
            if own:
                hidden -= menus.search([('id', 'child_of', own.id)])
        return frozenset(hidden.ids)

    @api.model
    def _visible_menu_ids(self, debug=False):
        with without_profiles():
            visible = super()._visible_menu_ids(debug)
        if hidden := self._access_studio_hidden_menus():
            # the models were checked without the profiles: forget these answers
            self.env._access_cache.clear()
            visible -= hidden
        return visible

    @api.model
    def load_menus_root(self):
        with without_profiles():
            root = super().load_menus_root()
        if not self._access_studio_hidden_menus():
            return root
        self.env._access_cache.clear()
        # an app disappears with its last menu
        visible = set(self.load_menus(False)['root']['children'])
        return dict(
            root,
            children=[menu for menu in root['children'] if menu['id'] in visible],
            all_menu_ids=[id_ for id_ in root['all_menu_ids'] if id_ in visible])

    @api.model
    def load_menus(self, debug):
        with without_profiles():
            menus = super().load_menus(debug)
        if not (hidden := self._access_studio_hidden_menus()):
            return menus
        self.env._access_cache.clear()
        menus = {id_: dict(menu) for id_, menu in menus.items() if id_ not in hidden}
        removed = True
        while removed:
            for menu in menus.values():
                menu['children'] = [id_ for id_ in menu['children'] if id_ in menus]
            # a folder left empty is useless
            removed = [id_ for id_, menu in menus.items()
                       if id_ != 'root' and not menu['children'] and not menu['action_id']]
            for id_ in removed:
                del menus[id_]
        return menus
