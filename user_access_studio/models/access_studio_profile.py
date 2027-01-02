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
import ipaddress
import re
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..client_address import client_address
from odoo.tools import frozendict

MANAGER_GROUP = 'user_access_studio.group_access_studio_manager'
NO_RULES = frozendict()

# Set while Odoo fills a cache shared by several users, which must not contain
# what the profiles of one of them remove.
_ignored = ContextVar('access_studio_ignored', default=False)


@contextmanager
def without_profiles():
    token = _ignored.set(True)
    try:
        yield
    finally:
        _ignored.reset(token)


def parse_networks(text):
    """Return the networks written in ``text``, separated by commas or spaces."""
    return tuple(
        ipaddress.ip_network(part, strict=False) for part in re.split(r'[\s,;]+', text or '') if part)


# Records the web client writes by itself while a user only looks at things.
ALWAYS_WRITABLE = frozenset({
    'res.users.settings', 'res.users.settings.volumes', 'mail.presence',
    'mail.push.device', 'mail.notification', 'discuss.channel.member',
    'discuss.channel.rtc.session',
})


class AccessStudioRuleMixin(models.AbstractModel):
    """A line of an access profile. Any change refreshes the cached rules."""
    _name = 'access.studio.rule.mixin'
    _description = 'Access Profile Rule'

    profile_id = fields.Many2one(
        'access.studio.profile', required=True, index=True, ondelete='cascade')
    model_id = fields.Many2one(
        'ir.model', string="Model", required=True, ondelete='cascade',
        domain="[('transient', '=', False), ('abstract', '=', False),"
               " ('model', 'not like', 'access.studio.')]")
    model_name = fields.Char(related='model_id.model', string="Model Name")

    @api.constrains('model_id')
    def _check_model_id(self):
        for rule in self:
            if rule.model_id.model.startswith('access.studio.'):
                raise ValidationError(self.env._("Access profiles cannot restrict their own settings."))

    @api.model_create_multi
    def create(self, vals_list):
        rules = super().create(vals_list)
        self.env['access.studio.profile']._clear_rules()
        return rules

    def write(self, vals):
        res = super().write(vals)
        self.env['access.studio.profile']._clear_rules()
        return res

    def unlink(self):
        res = super().unlink()
        self.env['access.studio.profile']._clear_rules()
        return res


class AccessStudioProfile(models.Model):
    """A set of restrictions for users or groups.

    Profiles only remove access: what a user may do is what the standard
    access rights allow, minus what every profile of that user forbids.
    """
    _name = 'access.studio.profile'
    _description = 'Access Profile'
    _inherit = ['mail.thread']
    _order = 'name, id'

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True, tracking=True)
    user_ids = fields.Many2many(
        'res.users', 'access_studio_profile_user_rel', 'profile_id', 'user_id',
        string="Users", help="The profile applies to these users, administrators included.")
    group_ids = fields.Many2many(
        'res.groups', 'access_studio_profile_group_rel', 'profile_id', 'group_id',
        string="Groups",
        help="The profile applies to every user of these groups, except access administrators.")
    company_ids = fields.Many2many(
        'res.company', 'access_studio_profile_company_rel', 'profile_id', 'company_id',
        string="Companies",
        help="Apply the profile only while one of these companies is selected. Empty: always.")
    date_start = fields.Date(string="From", tracking=True)
    date_end = fields.Date(string="Until", tracking=True, help="Last day the profile applies.")
    is_readonly = fields.Boolean(
        string="Read-Only System", tracking=True,
        help="The user can look at everything they have access to, but cannot create, edit or delete.")
    model_rule_ids = fields.One2many('access.studio.model.rule', 'profile_id', string="Models", copy=True)
    record_rule_ids = fields.One2many('access.studio.record.rule', 'profile_id', string="Records", copy=True)
    field_rule_ids = fields.One2many('access.studio.field.rule', 'profile_id', string="Fields", copy=True)

    view_rule_ids = fields.One2many('access.studio.view.rule', 'profile_id', string="Buttons and Tabs", copy=True)
    hidden_menu_ids = fields.Many2many(
        'ir.ui.menu', 'access_studio_profile_menu_rel', 'profile_id', 'menu_id',
        string="Hidden Menus", help="These menus and everything below them.")
    hidden_report_ids = fields.Many2many(
        'ir.actions.report', 'access_studio_profile_report_rel', 'profile_id', 'report_id',
        string="Blocked Reports", help="Removed from the Print menu and refused by the server.")
    hidden_action_ids = fields.Many2many(
        'ir.actions.server', 'access_studio_profile_action_rel', 'profile_id', 'action_id',
        string="Blocked Actions", domain=[('usage', '=', 'ir_actions_server')],
        help="Server actions removed from the Actions menu and refused by the server.")
    hide_chatter = fields.Boolean(string="Hide Chatter", tracking=True)
    block_login = fields.Boolean(
        string="Block Login", tracking=True,
        help="Refuse new logins, including by API, and close the open sessions.")
    allowed_ips = fields.Char(
        string="Allowed IP Addresses", tracking=True,
        help="Addresses or networks separated by commas, such as 203.0.113.7, 192.168.1.0/24. "
             "Empty: any address.")
    single_session = fields.Boolean(
        string="One Session at a Time", tracking=True,
        help="A new login closes the previous session of the user.")
    idle_minutes = fields.Integer(
        string="Log Out After", tracking=True, help="Minutes without any activity. 0: never.")
    disable_debug = fields.Boolean(string="No Developer Mode", tracking=True)
    rule_count = fields.Integer(string="Rules", compute='_compute_rule_count')

    _check_dates = models.Constraint(
        'CHECK (date_end IS NULL OR date_start IS NULL OR date_end >= date_start)',
        "The end date of a profile cannot be before its start date.")
    _check_idle_minutes = models.Constraint(
        'CHECK (idle_minutes >= 0)', "The number of minutes cannot be negative.")

    @api.constrains('allowed_ips')
    def _check_allowed_ips(self):
        for profile in self:
            try:
                parse_networks(profile.allowed_ips)
            except ValueError as error:
                raise ValidationError(self.env._("This IP address is not valid: %s", error)) from error

    @api.constrains('block_login', 'allowed_ips', 'user_ids', 'active')
    def _check_lockout(self):
        """Keep the person editing the profile, and one administrator, able to log in."""
        for profile in self.filtered('active'):
            if self.env.user not in profile.user_ids:
                continue
            if profile.block_login:
                raise ValidationError(self.env._("You cannot block your own login."))
            address = client_address()
            if address and profile.allowed_ips and not self._is_allowed_ip(
                    address, [parse_networks(profile.allowed_ips)]):
                raise ValidationError(self.env._(
                    "Your own address, %s, is not in the allowed list: you would be logged out.", address))
        managers = self.env.ref(MANAGER_GROUP).sudo().all_user_ids.filtered('active')
        blocked = self.sudo().search([('block_login', '=', True)]).user_ids
        if managers and not managers - blocked:
            raise ValidationError(self.env._("At least one access administrator must be able to log in."))

    @api.model
    def _is_allowed_ip(self, address, network_lists):
        """Whether ``address`` belongs to every list of networks."""
        try:
            address = ipaddress.ip_address(address)
        except ValueError:
            return False
        address = getattr(address, 'ipv4_mapped', None) or address
        return all(any(address in network for network in networks) for networks in network_lists)

    @api.depends('model_rule_ids', 'record_rule_ids', 'field_rule_ids', 'view_rule_ids',
                 'hidden_menu_ids', 'hidden_report_ids', 'hidden_action_ids')
    def _compute_rule_count(self):
        for profile in self:
            profile.rule_count = sum(len(profile[name]) for name in (
                'model_rule_ids', 'record_rule_ids', 'field_rule_ids', 'view_rule_ids',
                'hidden_menu_ids', 'hidden_report_ids', 'hidden_action_ids'))

    @api.model_create_multi
    def create(self, vals_list):
        profiles = super().create(vals_list)
        self._clear_rules()
        return profiles

    def write(self, vals):
        res = super().write(vals)
        self._clear_rules()
        return res

    def unlink(self):
        res = super().unlink()
        self._clear_rules()
        return res

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        return [
            dict(vals, name=self.env._("%s (copy)", profile.name))
            for profile, vals in zip(self, vals_list)
        ]

    @api.model
    def _clear_rules(self):
        """Forget the cached rules and every access decision made with them."""
        self.env.flush_all()
        self.env.transaction.invalidate_ormcache()
        self.env.invalidate_all()

    # ------------------------------------------------------------------
    # Rules of the current user
    # ------------------------------------------------------------------
    @api.model
    def _get_rules(self):
        """Return the combined rules of the current user, empty in superuser mode."""
        env = self.env
        if env.su or _ignored.get():
            return NO_RULES
        return self.sudo()._compile_rules(
            env.uid, tuple(env.companies.ids), fields.Date.to_string(fields.Date.today()))

    @api.model
    def _profiles_of_user(self, user, company_ids, today):
        """Return the profiles that apply to ``user`` on the given day."""
        group_ids = set(user._get_group_ids())
        is_manager = user.has_group(MANAGER_GROUP)
        day = fields.Date.to_date(today)
        return self.sudo().with_context(active_test=True).search([]).filtered(
            lambda profile:
                (not profile.date_start or profile.date_start <= day)
                and (not profile.date_end or profile.date_end >= day)
                and (not profile.company_ids or set(company_ids) & set(profile.company_ids.ids))
                and (user.id in profile.with_context(active_test=False).user_ids.ids
                     or (not is_manager and group_ids & set(profile.group_ids.ids))))

    @api.model
    @api.ormcache('uid', 'company_ids', 'today')
    def _compile_rules(self, uid, company_ids, today):
        """Merge the profiles of a user into one immutable structure."""
        profiles = self._profiles_of_user(self.env['res.users'].browse(uid), company_ids, today)
        if not profiles:
            return NO_RULES
        denied, domains = defaultdict(dict), defaultdict(list)
        hidden, readonly, required = defaultdict(dict), defaultdict(dict), defaultdict(dict)
        view_items = defaultdict(set)
        for profile in profiles:
            for rule in profile.view_rule_ids:
                view_items[rule.model_name].update(rule.item_ids._keys())
            for rule in profile.model_rule_ids:
                for operation in rule._denied_operations():
                    denied[rule.model_name].setdefault(operation, profile.name)
            for rule in profile.record_rule_ids:
                domains[rule.model_name].append((profile.name, rule.domain or '[]', rule._operations()))
            for rule in profile.field_rule_ids:
                target = {'hidden': hidden, 'readonly': readonly, 'required': required}[rule.access]
                target[rule.model_name].setdefault(rule.field_name, profile.name)
        readonly_profile = profiles.filtered('is_readonly')[:1]
        return frozendict({
            'system_readonly': readonly_profile.name or False,
            'denied': frozendict({model: frozendict(ops) for model, ops in denied.items()}),
            'domains': frozendict({model: tuple(items) for model, items in domains.items()}),
            'hidden': self._spread_to_related(hidden),
            'readonly': self._spread_to_related(readonly),
            'required': frozendict({model: frozendict(names) for model, names in required.items()}),
            'view_items': frozendict({model: frozenset(keys) for model, keys in view_items.items()}),
            'menus': frozenset(profiles.hidden_menu_ids.ids),
            'reports': frozendict({
                report.id: profile.name for profile in profiles for report in profile.hidden_report_ids}),
            'actions': frozendict({
                action.id: profile.name for profile in profiles for action in profile.hidden_action_ids}),
            'hide_chatter': any(profiles.mapped('hide_chatter')),
            'block_login': profiles.filtered('block_login')[:1].name or False,
            'networks': tuple(
                parse_networks(profile.allowed_ips) for profile in profiles if profile.allowed_ips),
            'single_session': any(profiles.mapped('single_session')),
            'idle_minutes': min((profile.idle_minutes for profile in profiles if profile.idle_minutes), default=0),
            'disable_debug': any(profiles.mapped('disable_debug')),
        })

    @api.model
    def _spread_to_related(self, rules):
        """Extend field rules to the fields that only mirror a restricted field.

        Otherwise the cost hidden on the product template could still be read on
        the variant, or through any related field.
        """
        if not rules:
            return frozendict()
        memo = {}

        def source(model_name, field_name):
            key = (model_name, field_name)
            if key not in memo:
                memo[key] = rules.get(model_name, {}).get(field_name)
                field = self.env.registry[model_name]._fields.get(field_name)
                if not memo[key] and field is not None and field.related:
                    path = field.related
                    current = model_name
                    for name in path.split('.') if isinstance(path, str) else path:
                        step = self.env.registry[current]._fields.get(name)
                        if step is None:
                            break
                        if origin := source(current, name):
                            memo[key] = origin
                            break
                        if not step.relational:
                            break
                        current = step.comodel_name
            return memo[key]

        result = {}
        for model_name, model_class in self.env.registry.items():
            names = {}
            for field_name, field in model_class._fields.items():
                if (field.related or model_name in rules) and (origin := source(model_name, field_name)):
                    names[field_name] = origin
            if names:
                result[model_name] = frozendict(names)
        return frozendict(result)
