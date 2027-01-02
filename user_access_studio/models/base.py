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
import logging
from contextlib import contextmanager
from contextvars import ContextVar

from odoo import api, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

from .access_studio_profile import ALWAYS_WRITABLE

_logger = logging.getLogger(__name__)

NUMERIC_TYPES = ('integer', 'float', 'monetary')

# Set while the server itself copies values, so that duplicating a record keeps
# its hidden and read-only values. A context key could be sent by the client.
_copying = ContextVar('access_studio_copying', default=False)


# Set while describing the fields of a view: a hidden field stays known to the
# web client, because other parts of the view may refer to it, without its value.
_describing = ContextVar('access_studio_describing', default=False)


@contextmanager
def server_copy():
    token = _copying.set(True)
    try:
        yield
    finally:
        _copying.reset(token)


class Base(models.AbstractModel):
    """Enforce access profiles on every model.

    Creating, editing, deleting and the visible records go through
    ``_access_domain``, the one place where Odoo 20 decides on access.

    The value of a hidden field is removed wherever it can leave the server:
    read, search, grouping, export and download. Python code run by standard
    features can still use it, so hiding a cost does not break a sale.
    """
    _inherit = 'base'

    # ------------------------------------------------------------------
    # Models and records
    # ------------------------------------------------------------------
    @api.model
    def _access_domain(self, operation):
        domain = super()._access_domain(operation)
        if self.env.su or domain.is_false():
            return domain
        return domain & self._access_studio_limit(operation)[0]

    @api.model
    def _access_studio_limit(self, operation):
        """Return the domain left by the profiles and the profile to blame."""
        rules = self.env['access.studio.profile']._get_rules()
        if not rules or self._name.startswith('access.studio.'):
            return Domain.TRUE, False
        if profile := rules['denied'].get(self._name, {}).get(operation):
            return Domain.FALSE, profile
        if (
            operation != 'read' and rules['system_readonly']
            and not self._transient and self._name not in ALWAYS_WRITABLE
        ):
            return Domain.FALSE, rules['system_readonly']
        domain, blamed, context = Domain.TRUE, False, None
        for profile, expression, operations in rules['domains'].get(self._name, ()):
            if operation not in operations:
                continue
            if context is None:
                context = self.env['ir.access']._eval_context()
            try:
                limit = Domain(safe_eval(expression, context))
                limit.validate(self.sudo())
            except Exception:  # noqa: BLE001 a broken filter must never open access
                _logger.exception(
                    "Access profile %r: the filter on %s is broken, access is blocked", profile, self._name)
                return Domain.FALSE, profile
            domain &= limit
            blamed = blamed or profile
        if blamed and operation == 'read' and self._name == 'res.partner':
            # the interface cannot start without the contact of the user
            domain |= Domain('id', '=', self.env.user.partner_id.id)
        return domain, blamed

    def _make_access_error_message(self, operation, domain):
        limit, profile = self._access_studio_limit(operation)
        if profile and (
            limit.is_false()
            or self._origin - self._origin.sudo().with_context(active_test=False).filtered_domain(limit)
        ):
            return self._access_studio_error(operation, profile)
        return super()._make_access_error_message(operation, domain)

    @api.model
    def _access_studio_error(self, operation, profile, field=None):
        """Return the error shown to a user stopped by a profile."""
        _ = self.env._
        document = self.env['ir.model']._get(self._name).name or self._name
        if field:
            message = _(
                "The access profile \"%(profile)s\" does not let you use the field \"%(field)s\" of %(document)s.",
                profile=profile, field=field.get_description(self.env, ['string'])['string'], document=document)
            self.env['access.studio.log']._add(self.env.user, operation, message, profile, self)
            return AccessError(message)
        action = {
            'read': _("see"), 'create': _("create"), 'write': _("edit"), 'unlink': _("delete"),
            'copy': _("duplicate"), 'archive': _("archive or unarchive"),
            'import': _("import"), 'export': _("export"),
        }[operation]
        message = _(
            "The access profile \"%(profile)s\" does not let you %(action)s %(document)s records.",
            profile=profile, action=action, document=document)
        self.env['access.studio.log']._add(self.env.user, operation, message, profile, self)
        return AccessError(message)

    @api.model
    def _access_studio_check(self, operation):
        """Raise if a profile forbids an operation unknown to standard access rights."""
        rules = self.env['access.studio.profile']._get_rules()
        if rules and (profile := rules['denied'].get(self._name, {}).get(operation)):
            raise self._access_studio_error(operation, profile)

    def copy(self, default=None):
        self._access_studio_check('copy')
        rules = self.env['access.studio.profile']._get_rules()
        if not rules or not (rules['hidden'] or rules['readonly']):
            return super().copy(default)
        for name in default or {}:
            field = self._fields.get(name)
            if field is not None:
                self.check_field_access(field, 'write')
                if field.type in ('one2many', 'many2many') and default[name]:
                    # the lines come from the caller: check them like any other
                    return super().copy(default)
        with server_copy():
            return super().copy(default)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if not _copying.get() and (hidden := self._access_studio_fields('hidden')):
            vals_list = [{name: value for name, value in vals.items() if name not in hidden} for vals in vals_list]
        return vals_list

    @api.model
    def load(self, fields, data):
        self._access_studio_check('import')
        return super().load(fields, data)

    def export_data(self, fields_to_export):
        self._access_studio_check('export')
        for path in fields_to_export:
            self._access_studio_check_path(path.split('@')[0].replace('/', '.'))
        return super().export_data(fields_to_export)

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------
    @api.model
    def _access_studio_fields(self, access):
        """Return ``{field name: profile}`` for the given kind of field rule."""
        rules = self.env['access.studio.profile']._get_rules()
        return rules[access].get(self._name, {}) if rules else {}

    @api.model
    def _has_field_access(self, field, operation):
        if operation == 'write' and not self.env.su and not _copying.get() and (
            field.name in self._access_studio_fields('hidden')
            or field.name in self._access_studio_fields('readonly')
        ):
            return False
        return super()._has_field_access(field, operation)

    @api.model
    def check_field_access(self, field, operation):
        if operation == 'write' and not self.env.su and not _copying.get():
            profile = (self._access_studio_fields('hidden').get(field.name)
                       or self._access_studio_fields('readonly').get(field.name))
            if profile:
                raise self._access_studio_error(operation, profile, field)
        return super().check_field_access(field, operation)

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        res = super().fields_get(allfields, attributes)
        for name in self._access_studio_fields('hidden'):
            if not _describing.get():
                res.pop(name, None)
            elif name in res:
                for key in ('searchable', 'sortable', 'groupable', 'exportable', 'required', 'aggregator'):
                    if key in res[name]:
                        res[name][key] = False
        if self._active_name in res and 'readonly' in res[self._active_name]:
            rules = self.env['access.studio.profile']._get_rules()
            if rules and 'archive' in rules['denied'].get(self._name, {}):
                # the web client offers to archive only when it can edit this field
                res[self._active_name]['readonly'] = True
        if attributes is None or 'required' in attributes:
            for name in self._access_studio_fields('required'):
                if name in res:
                    res[name]['required'] = True
        return res

    @api.model
    def get_views(self, views, options=None):
        token = _describing.set(True)
        try:
            result = super().get_views(views, options)
        finally:
            _describing.reset(token)
        rules = self.env['access.studio.profile']._get_rules()
        if rules and (rules['reports'] or rules['actions']):
            for view in result['views'].values():
                for key, kind in (('print', 'reports'), ('action', 'actions')):
                    if view.get('toolbar', {}).get(key):
                        view['toolbar'][key] = [
                            action for action in view['toolbar'][key] if action['id'] not in rules[kind]]
        return result

    @api.readonly
    def read(self, fields=None, load='_classic_read'):
        if fields is None and self._access_studio_fields('hidden'):
            fields = list(self.fields_get(attributes=[]))
        return super().read(fields, load)

    def _read_format(self, fnames, load='_classic_read'):
        """Blank the hidden fields: every method returning values ends here."""
        hidden = self._access_studio_fields('hidden')
        masked = [name for name in fnames if name in hidden]
        if not masked:
            return super()._read_format(fnames, load)
        rows = super()._read_format([name for name in fnames if name not in hidden], load)
        for row in rows:
            for name in masked:
                field_type = self._fields[name].type
                row[name] = (0 if field_type in NUMERIC_TYPES
                             else [] if field_type in ('one2many', 'many2many') else False)
        return rows

    @api.model
    def _access_studio_visible_spec(self, spec):
        """Return a web client field specification without the hidden fields."""
        hidden = self._access_studio_fields('hidden')
        result = {}
        for name, options in spec.items():
            if name in hidden:
                continue
            field = self._fields.get(name)
            if field is not None and field.relational and options.get('fields'):
                comodel = self.env[field.comodel_name]
                options = dict(options, fields=comodel._access_studio_visible_spec(options['fields']))
            result[name] = options
        return result

    def onchange(self, values, field_names, fields_spec):
        if self._access_studio_hides_fields():
            fields_spec = self._access_studio_visible_spec(fields_spec)
            values = {name: value for name, value in values.items()
                      if name not in self._access_studio_fields('hidden')}
            field_names = [name for name in field_names if name not in self._access_studio_fields('hidden')]
        return super().onchange(values, field_names, fields_spec)

    def get_field_translations(self, field_name, langs=None):
        self._access_studio_check_path(field_name)
        return super().get_field_translations(field_name, langs)

    @api.model
    def _access_studio_check_path(self, path):
        """Raise if a dotted path such as ``product_id.standard_price`` uses a hidden field."""
        model = self
        for name in path.split(':')[0].split('.'):
            field = model._fields.get(name)
            if field is None:
                return
            if profile := model._access_studio_fields('hidden').get(name):
                raise model._access_studio_error('read', profile, field)
            if not field.relational:
                return
            model = self.env[field.comodel_name]

    @api.model
    def _access_studio_check_domain(self, domain):
        """Raise if a filter would reveal the value of a hidden field."""
        for condition in Domain(domain or []).iter_conditions():
            self._access_studio_check_path(condition.field_expr)
            if 'any' in condition.operator and isinstance(condition.value, (Domain, list, tuple)):
                model = self
                for name in condition.field_expr.split('.'):
                    field = model._fields.get(name)
                    if field is None or not field.relational:
                        break
                    model = self.env[field.comodel_name]
                else:
                    model._access_studio_check_domain(condition.value)

    @api.model
    def _access_studio_order(self, order):
        """Drop hidden fields from a sort order, which would reveal their ranking."""
        if not order:
            return order
        kept = []
        for term in order.split(','):
            try:
                self._access_studio_check_path(term.split()[0] if term.split() else '')
            except AccessError:
                continue
            kept.append(term)
        return ','.join(kept) or None

    @api.model
    def _access_studio_hides_fields(self):
        rules = self.env['access.studio.profile']._get_rules()
        return bool(rules and rules['hidden'])

    def _search(self, domain, offset=0, limit=None, order=None, *, active_test=True, bypass_access=False):
        if not bypass_access and self._access_studio_hides_fields():
            self._access_studio_check_domain(domain)
            order = self._access_studio_order(order)
        return super()._search(
            domain, offset=offset, limit=limit, order=order,
            active_test=active_test, bypass_access=bypass_access)

    @api.model
    def _read_group(self, domain, groupby=(), aggregates=(), having=(), offset=0, limit=None, order=None):
        if self._access_studio_hides_fields():
            self._access_studio_check_domain(domain)
            self._access_studio_check_domain(having)
            for spec in (*groupby, *aggregates):
                self._access_studio_check_path(spec)
            order = self._access_studio_order(order)
        return super()._read_group(
            domain, groupby=groupby, aggregates=aggregates, having=having,
            offset=offset, limit=limit, order=order)

    @api.model
    def _read_grouping_sets(self, domain, grouping_sets, aggregates=(), order=None):
        if self._access_studio_hides_fields():
            self._access_studio_check_domain(domain)
            for spec in (*(spec for specs in grouping_sets for spec in specs), *aggregates):
                self._access_studio_check_path(spec)
            order = self._access_studio_order(order)
        return super()._read_grouping_sets(domain, grouping_sets, aggregates=aggregates, order=order)

    # ------------------------------------------------------------------
    # Create and write
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if required := self._access_studio_fields('required'):
            records._access_studio_check_required(required)
        return records

    def write(self, vals):
        if self._active_name and self._active_name in vals:
            self._access_studio_check('archive')
        res = super().write(vals)
        if required := self._access_studio_fields('required'):
            self._access_studio_check_required([name for name in required if name in vals])
        return res

    def _access_studio_check_required(self, names):
        """Raise if a field required by a profile is empty."""
        for name in names:
            field = self._fields[name]
            if field.type in ('boolean', *NUMERIC_TYPES):
                continue
            if any(not record[name] for record in self):
                raise ValidationError(self.env._(
                    "The field \"%(field)s\" is required by your access profile.",
                    field=field.get_description(self.env, ['string'])['string']))
