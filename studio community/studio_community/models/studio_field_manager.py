import hashlib
import re

from lxml import etree

from odoo import Command, api, models
from odoo.exceptions import UserError, ValidationError

from .studio_report_builder import REPORT_KEY_PREFIX

FIELD_TYPES = (
    'char', 'text', 'html', 'integer', 'float', 'monetary', 'boolean', 'date', 'datetime',
    'selection', 'many2one', 'one2many', 'many2many', 'binary',
)
RELATIONAL_TYPES = ('many2one', 'one2many', 'many2many')


class StudioFieldManager(models.AbstractModel):
    _name = 'studio.field.manager'
    _inherit = ['studio.community.mixin']
    _description = "Studio Field Manager"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @api.model
    def create_field(self, model, values):
        """ Create a custom field on ``model`` and return its technical name. """
        self._check_studio_access()
        field = self._create_field(model, values)
        self._log_studio_change(
            'field', self.env._("Field %s created", field.field_description), model=model,
        )
        return field.name

    @api.model
    def update_field(self, model, name, values):
        """ Change the properties of a field: every property of a custom field,
        only the label and the help of a standard one. """
        self._check_studio_access()
        field = self._get_field(model, name)
        vals = {}
        if 'label' in values:
            if not values['label']:
                raise UserError(self.env._("A field needs a label."))
            vals['field_description'] = values['label']
        if 'help' in values:
            vals['help'] = values['help'] or False
        if field.state == 'manual':
            for key in ('required', 'readonly', 'copied'):
                if key in values:
                    vals[key] = bool(values[key])
            if 'selection' in values and field.ttype == 'selection':
                vals['selection_ids'] = self._prepare_selection_commands(field, values['selection'])
            if 'domain' in values and field.ttype in RELATIONAL_TYPES:
                vals['domain'] = values['domain'] or '[]'
        if vals:
            field.write(vals)
            self._log_studio_change(
                'field', self.env._("Field %s updated", field.field_description), model=model,
            )
        return True

    @api.model
    def delete_field(self, model, name):
        """ Delete a custom field, removing it from the views first. """
        self._check_studio_access()
        field = self._get_field(model, name)
        if field.state != 'manual':
            raise UserError(self.env._(
                "%s is a standard field: it can be removed from a view, not deleted.",
                field.field_description,
            ))
        label = field.field_description
        self._remove_field_from_views(model, name)
        self._remove_field_from_reports(model, name)
        field.unlink()
        self._log_studio_change('field', self.env._("Field %s deleted", label), model=model)
        return True

    @api.model
    def get_field_details(self, model, name):
        """ Return the stored definition of a field, for the properties panel. """
        self._check_studio_access()
        field = self._get_field(model, name)
        return {
            'name': field.name,
            'label': field.field_description,
            'help': field.help or '',
            'type': field.ttype,
            'manual': field.state == 'manual',
            'required': field.required,
            'readonly': field.readonly,
            'copied': field.copied,
            'store': field.store,
            'relation': field.relation or '',
            'relation_field': field.relation_field or '',
            'related': field.related or '',
            'domain': field.domain or '[]',
            'selection': [[option.value, option.name] for option in field.selection_ids],
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _get_field(self, model, name):
        self._get_studio_model(model)
        field = self.env['ir.model.fields']._get(model, name)
        if not field:
            raise UserError(self.env._("Field %(field)s does not exist on %(model)s.", field=name, model=model))
        return field

    @api.model
    def _slugify(self, label):
        slug = re.sub(r'[^a-z0-9]+', '_', (label or '').lower()).strip('_')
        return slug[:40] or 'field'

    @api.model
    def _get_unique_field_name(self, model, base_name):
        """ Return a technical name derived from ``base_name`` free on ``model``. """
        name = base_name if base_name.startswith('x_') else f'x_{base_name}'
        existing = self.env[model]._fields
        candidate, index = name, 1
        while candidate in existing:
            index += 1
            candidate = f'{name}_{index}'
        return candidate

    @api.model
    def _create_field(self, model, values):
        Model = self._get_studio_model(model)
        ttype = values.get('type')
        if ttype not in FIELD_TYPES:
            raise UserError(self.env._("Unsupported field type: %s", ttype))
        label = (values.get('label') or '').strip()
        if not label:
            raise UserError(self.env._("A field needs a label."))
        name = self._get_unique_field_name(model, self._slugify(values.get('name') or label))
        vals = {
            'name': name,
            'model_id': self.env['ir.model']._get_id(model),
            'field_description': label,
            'ttype': ttype,
            'help': values.get('help') or False,
            'required': bool(values.get('required')),
            'readonly': bool(values.get('readonly')),
            'copied': bool(values.get('copied', ttype != 'one2many')),
        }

        related = (values.get('related') or '').strip()
        if related:
            target = self._resolve_related(Model, related)
            if target.type != ttype:
                raise UserError(self.env._(
                    "The related field %(path)s is of type %(type)s.", path=related, type=target.type,
                ))
            vals.update(related=related, store=False, readonly=True, copied=False, required=False)
            if target.relational:
                vals['relation'] = target.comodel_name
            return self.env['ir.model.fields'].create(vals)

        if ttype == 'selection':
            options = values.get('selection') or []
            if not options:
                raise UserError(self.env._("Add at least one option to the selection."))
            vals['selection_ids'] = [
                Command.create({'value': str(value), 'name': str(option_label), 'sequence': sequence})
                for sequence, (value, option_label) in enumerate(options)
            ]
        elif ttype in RELATIONAL_TYPES:
            relation = values.get('relation')
            self._get_studio_model(relation)
            vals['relation'] = relation
            vals['domain'] = values.get('domain') or '[]'
            if ttype == 'many2one':
                vals['on_delete'] = 'restrict' if vals['required'] else 'set null'
            elif ttype == 'one2many':
                vals['relation_field'] = values.get('relation_field') or self._create_inverse_field(model, relation).name
            else:
                vals['relation_table'] = self._get_relation_table(Model, name)
                vals['column1'] = 'id1'
                vals['column2'] = 'id2'
        elif ttype == 'monetary':
            vals['currency_field'] = self._get_currency_field(model)
        return self.env['ir.model.fields'].create(vals)

    @api.model
    def _get_relation_table(self, Model, name):
        """ Return the name of the table of the many2many field ``name``. It
        must fit in a PostgreSQL identifier and stay specific to the field:
        two fields sharing a table would share their values. """
        table = f"x_{Model._table}_{name[2:]}_rel"
        if len(table) > 63:
            digest = hashlib.sha1(table.encode()).hexdigest()[:8]
            table = f"{table[:50]}_{digest}_rel"
        return table

    @api.model
    def _resolve_related(self, Model, path):
        """ Return the field a dotted ``path`` leads to from ``Model``. """
        field = None
        for name in path.split('.'):
            field = Model._fields.get(name)
            if not field:
                raise UserError(self.env._("Unknown field %(field)s in %(path)s.", field=name, path=path))
            if field.relational:
                Model = self.env[field.comodel_name]
        return field

    @api.model
    def _create_inverse_field(self, model, comodel):
        """ Create on ``comodel`` the many2one a one2many of ``model`` relies on. """
        Model = self.env[model]
        name = self._get_unique_field_name(comodel, f"{self._slugify(Model._table)}_id")
        return self.env['ir.model.fields'].create({
            'name': name,
            'model_id': self.env['ir.model']._get_id(comodel),
            'field_description': Model._description,
            'ttype': 'many2one',
            'relation': model,
            'on_delete': 'cascade',
            'copied': True,
        })

    @api.model
    def _get_currency_field(self, model):
        """ Return the name of the currency field of ``model``, creating one if needed. """
        fields = self.env[model]._fields
        for name in ('currency_id', 'x_currency_id'):
            if name in fields and fields[name].comodel_name == 'res.currency':
                return name
        return self.env['ir.model.fields'].create({
            'name': 'x_currency_id',
            'model_id': self.env['ir.model']._get_id(model),
            'field_description': self.env._("Currency"),
            'ttype': 'many2one',
            'relation': 'res.currency',
            'on_delete': 'set null',
            'copied': True,
        }).name

    @api.model
    def _prepare_selection_commands(self, field, options):
        """ Return the commands turning the options of ``field`` into ``options``. """
        if not options:
            raise UserError(self.env._("Add at least one option to the selection."))
        existing = {option.value: option for option in field.selection_ids}
        commands = []
        for sequence, (value, label) in enumerate(options):
            option = existing.pop(str(value), None)
            if option:
                commands.append(Command.update(option.id, {'name': str(label), 'sequence': sequence}))
            else:
                commands.append(Command.create({'value': str(value), 'name': str(label), 'sequence': sequence}))
        commands.extend(Command.delete(option.id) for option in existing.values())
        return commands

    @api.model
    def _remove_field_from_views(self, model, name):
        """ Remove the field ``name`` from every view of ``model``. """
        Editor = self.env['studio.view.editor']
        View = self.env['ir.ui.view'].with_context(active_test=False, lang=None)
        # First strip direct references from Studio extension views so Odoo's
        # field unlink check does not reject a field masked by position="replace".
        studio_views = View.search([
            ('model', '=', model),
            ('is_studio_view', '=', True),
        ])
        for sview in studio_views:
            specs = etree.fromstring(sview.arch)
            if not self._strip_field_from_specs(specs, name):
                continue
            try:
                with self.env.cr.savepoint():
                    sview.arch = etree.tostring(specs, encoding='unicode')
            except ValidationError:
                # other changes are anchored on the field: keep the specs as
                # they are, the removal below hides the field instead
                continue

        views = View.search([('model', '=', model), ('mode', '=', 'primary')])
        for view in views:
            tree = etree.fromstring(view.get_combined_arch())
            # a field nested in another one belongs to the model of a subview
            nodes = tree.xpath(
                "//field[@name=$name][not(ancestor::field)] | //label[@for=$name][not(ancestor::field)]",
                name=name,
            )
            if nodes and view.type in Editor._get_view_types():
                root = tree.getroottree()
                Editor.with_context(skip_studio_view_log=True).edit_view(
                    model, view.type, view.id,
                    [{'op': 'remove', 'target': root.getpath(node)} for node in nodes],
                )

    @api.model
    def _strip_field_from_specs(self, specs, name):
        """ Remove from the inheritance ``specs`` the nodes adding the field
        ``name`` and the specs changing it. Return whether something changed. """
        changed = False
        for node in specs.xpath(
            "//field[@name=$name][not(ancestor::field)] | //label[@for=$name][not(ancestor::field)]",
            name=name,
        ):
            node.getparent().remove(node)
            changed = True
        anchors = (f"//field[@name='{name}']", f'//field[@name="{name}"]')
        # nested specs first: removing a move may leave its parent empty
        for xpath in reversed(specs.xpath("//xpath")):
            position = xpath.get('position')
            if xpath.get('expr') in anchors and position in ('attributes', 'replace', 'move'):
                xpath.getparent().remove(xpath)
                changed = True
            elif changed and position in ('inside', 'before', 'after') and not len(xpath):
                xpath.getparent().remove(xpath)
        return changed

    @api.model
    def _remove_field_from_reports(self, model, name):
        """ Remove rows displaying ``name`` from Studio PDF reports of ``model``. """
        reports = self.env['ir.actions.report'].search([
            ('model', '=', model),
            ('report_name', '=like', f'{REPORT_KEY_PREFIX}%'),
        ])
        if not reports:
            return
        views = self.env['ir.ui.view'].with_context(active_test=False, lang=None).search([
            ('key', 'in', reports.mapped('report_name')),
            ('type', '=', 'qweb'),
        ])
        expr = f".//*[@t-field='doc.{name}']"
        for view in views:
            tree = etree.fromstring(view.arch)
            rows = tree.xpath(f"//tr[{expr}]")
            if rows:
                for row in rows:
                    row.getparent().remove(row)
                view.arch = etree.tostring(tree, encoding='unicode')
