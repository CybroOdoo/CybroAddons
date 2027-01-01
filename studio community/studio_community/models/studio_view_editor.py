import copy
import re

from lxml import etree
from lxml.builder import E

from odoo import api, models
from odoo.exceptions import UserError, ValidationError

VIEW_TYPES = ('form', 'list', 'kanban', 'search', 'calendar', 'pivot', 'graph')
STUDIO_VIEW_PRIORITY = 9999
XML_NAME_RE = re.compile(r'^[A-Za-z_][\w.\-:]*$')
POSITIONS = ('before', 'after', 'inside')
FIELD_ATTRIBUTES = (
    'string', 'type', 'required', 'readonly', 'relation', 'relation_field', 'selection',
    'help', 'store', 'sortable', 'searchable', 'groupable', 'currency_field',
)


class StudioViewEditor(models.AbstractModel):
    _name = 'studio.view.editor'
    _inherit = ['studio.community.mixin']
    _description = "Studio View Editor"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @api.model
    def get_editor_data(self, model, view_type, view_id=False):
        """ Return what the editor needs to display the view of ``model``. """
        self._check_studio_access()
        Model = self._get_studio_model(model)
        self._check_view_type(view_type)
        base_view = self._get_base_view(model, view_type, view_id)
        if base_view:
            arch = base_view.get_combined_arch()
        else:
            arch = etree.tostring(self._get_default_arch(Model, view_type), encoding='unicode')
        studio_view = self._get_studio_view(base_view)
        Change = self.env['studio.customization']
        change_domain = [('view_id', '=', studio_view.id)] if studio_view else [('id', '=', 0)]
        states = dict(Change._read_group(change_domain, ['state'], ['__count']))
        return {
            'model': model,
            'model_name': Model._description,
            'is_custom_model': bool(Model._custom),
            'view_type': view_type,
            'view_id': base_view.id,
            'view_name': base_view.name or '',
            'view_xml_id': base_view.xml_id or '',
            'studio_view_id': studio_view.id,
            'arch': arch,
            'fields': self._get_fields_description(Model),
            'available_types': self._get_available_types(model),
            'can_undo': bool(states.get('done')),
            'can_redo': bool(states.get('undone')),
            'change_count': states.get('done', 0),
        }

    @api.model
    def edit_view(self, model, view_type, view_id, operations):
        """ Apply ``operations`` on the view and return the refreshed editor data.

        Each operation is a dict with an ``op`` key among ``add``, ``move``,
        ``remove`` and ``set``, and a ``target`` path locating a node in the
        combined architecture the editor currently displays.
        """
        self._check_studio_access()
        Model = self._get_studio_model(model)
        self._check_view_type(view_type)
        if not operations:
            raise UserError(self.env._("There is nothing to change."))
        base_view = self._get_base_view(model, view_type, view_id) or self._create_base_view(Model, view_type)
        studio_view = self._get_studio_view(base_view, create=True)
        arch_before = studio_view.arch
        specs = etree.fromstring(arch_before)
        tree = etree.fromstring(base_view.get_combined_arch())

        # resolve every node first: applying a spec shifts the positions the
        # editor computed its paths from
        for operation in operations:
            operation['target_node'] = self._locate(tree, operation.get('target'))
            if operation.get('op') == 'move':
                operation['source_node'] = self._locate(tree, operation.get('source'))

        View = self.env['ir.ui.view']
        labels = []
        for operation in operations:
            spec, label = self._prepare_spec(Model, tree, operation)
            specs.append(spec)
            labels.append(label)
            tree = View.apply_inheritance_specs(tree, E.data(copy.deepcopy(spec)))

        # writing the architecture validates the combined view; a failure
        # raises and the whole edit is rolled back with the transaction
        try:
            studio_view.arch = etree.tostring(specs, encoding='unicode')
        except SyntaxError as error:
            # the view validation parses the expressions of the attributes
            raise UserError(self.env._("Invalid expression: %s", error.text or error.msg)) from error
        except ValidationError as error:
            # keep the reason, drop the excerpt of the architecture preceding it
            reason = str(error).strip().rsplit('\n\n', 1)[-1]
            raise UserError(self.env._("This change would make the view invalid.\n%s", reason)) from error
        Change = self.env['studio.customization']
        Change.search([('view_id', '=', studio_view.id), ('state', '=', 'undone')]).unlink()
        if not self.env.context.get('skip_studio_view_log'):
            self._log_studio_change(
                'view', labels[0] if len(labels) == 1 else self.env._("%s changes", len(labels)),
                model=model, view_id=studio_view.id, view_type=view_type,
                arch_before=arch_before, arch_after=studio_view.arch,
            )
        return self.get_editor_data(model, view_type, base_view.id)

    @api.model
    def undo(self, model, view_type, view_id):
        return self._step_history(model, view_type, view_id, 'done', 'id desc', 'action_undo')

    @api.model
    def redo(self, model, view_type, view_id):
        return self._step_history(model, view_type, view_id, 'undone', 'id', 'action_redo')

    @api.model
    def reset_view(self, model, view_type, view_id):
        """ Drop every Studio change made on the view. """
        self._check_studio_access()
        base_view = self._get_base_view(model, view_type, view_id)
        studio_view = self._get_studio_view(base_view)
        if studio_view:
            studio_view.unlink()
            self._log_studio_change(
                'view', self.env._("View reset to its original"), model=model, view_type=view_type,
            )
        return self.get_editor_data(model, view_type, base_view.id)

    @api.model
    def create_view(self, model, view_type, action_id=False):
        """ Create the default ``view_type`` view of ``model`` and enable it on the action. """
        self._check_studio_access()
        Model = self._get_studio_model(model)
        self._check_view_type(view_type)
        base_view = self._get_base_view(model, view_type) or self._create_base_view(Model, view_type)
        if view_type != 'search':
            Action = self.env['ir.actions.act_window']
            action = Action.browse(action_id).exists() if action_id else Action.search(
                [('res_model', '=', model), ('target', '=', 'current')], limit=1,
            )
            if action:
                modes = (action.view_mode or '').split(',')
                if view_type not in modes:
                    action.view_mode = ','.join([*filter(None, modes), view_type])
        self._log_studio_change(
            'view', self.env._("%s view created", view_type.capitalize()), model=model, view_type=view_type,
        )
        return self.get_editor_data(model, view_type, base_view.id)

    @api.model
    def get_groups(self):
        """ Return the groups an element can be restricted to: those with an
        external identifier, as views reference groups by it. """
        self._check_studio_access()
        groups = self.env['res.groups'].search([])
        xml_ids = groups._get_external_ids()
        return [
            {'id': group.id, 'name': group.full_name, 'xml_id': xml_ids[group.id][0]}
            for group in groups if xml_ids.get(group.id)
        ]

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    @api.model
    def _get_view_types(self):
        return VIEW_TYPES

    @api.model
    def _check_view_type(self, view_type):
        if view_type not in VIEW_TYPES:
            raise UserError(self.env._("Studio cannot edit %s views.", view_type))

    @api.model
    def _get_base_view(self, model, view_type, view_id=False):
        """ Return the primary view the Studio changes are attached to. """
        View = self.env['ir.ui.view'].with_context(lang=None)
        view = View.browse(view_id).exists() if view_id else View.browse()
        if view and (view.model != model or view.type != view_type):
            view = View.browse()
        if not view:
            view = View.browse(View.default_view(model, view_type))
        while view.mode == 'extension' and view.inherit_id:
            view = view.inherit_id
        return view

    @api.model
    def _get_studio_view(self, base_view, create=False):
        View = self.env['ir.ui.view'].with_context(lang=None)
        if not base_view:
            return View.browse()
        studio_view = View.search([
            ('inherit_id', '=', base_view.id),
            ('is_studio_view', '=', True),
            ('mode', '=', 'extension'),
        ], limit=1)
        if not studio_view and create:
            studio_view = View.create({
                'name': f"Studio: {base_view.name}",
                'model': base_view.model,
                'type': base_view.type,
                'inherit_id': base_view.id,
                'mode': 'extension',
                'priority': STUDIO_VIEW_PRIORITY,
                'is_studio_view': True,
                'arch': '<data/>',
            })
        return studio_view

    @api.model
    def _get_default_arch(self, Model, view_type):
        if view_type == 'calendar':
            try:
                return Model._get_default_calendar_view()
            except UserError:
                date_field = next(
                    (
                        name for name, field in Model._fields.items()
                        if field.type in ('date', 'datetime')
                        and field.store
                        and name not in ('create_date', 'write_date')
                    ),
                    None,
                )
                if not date_field:
                    raise
                view = E.calendar(string=Model._description, date_start=date_field)
                view.append(E.field(name=Model._rec_name_fallback()))
                return view
        return getattr(Model, f'_get_default_{view_type}_view')()

    @api.model
    def _create_base_view(self, Model, view_type):
        """ Materialise the default view the web client generates on the fly. """
        arch = self._get_default_arch(Model, view_type)
        return self.env['ir.ui.view'].with_context(lang=None).create({
            'name': f"{Model._name}.view.{view_type}",
            'model': Model._name,
            'type': view_type,
            'arch': etree.tostring(arch, encoding='unicode'),
        })

    @api.model
    def _get_available_types(self, model):
        groups = self.env['ir.ui.view']._read_group(
            [('model', '=', model), ('mode', '=', 'primary'), ('type', 'in', VIEW_TYPES)],
            ['type'], ['__count'],
        )
        existing = {view_type for view_type, _count in groups}
        return [{'type': view_type, 'exists': view_type in existing} for view_type in VIEW_TYPES]

    @api.model
    def _get_fields_description(self, Model):
        description = Model.fields_get(attributes=FIELD_ATTRIBUTES)
        for name, values in description.items():
            values['manual'] = bool(Model._fields[name].manual)
            values['name'] = name
        return description

    @api.model
    def _step_history(self, model, view_type, view_id, state, order, method):
        self._check_studio_access()
        base_view = self._get_base_view(model, view_type, view_id)
        studio_view = self._get_studio_view(base_view)
        change = self.env['studio.customization'].search(
            [('view_id', '=', studio_view.id), ('state', '=', state)], order=order, limit=1,
        ) if studio_view else None
        if not change:
            raise UserError(self.env._("There is no change left."))
        getattr(change, method)()
        return self.get_editor_data(model, view_type, base_view.id)

    # ------------------------------------------------------------------
    # Inheritance specs
    # ------------------------------------------------------------------

    @api.model
    def _locate(self, tree, path):
        """ Return the node of ``tree`` designated by the positional ``path``. """
        if not isinstance(path, str) or not re.fullmatch(r'(/[A-Za-z_][\w.\-]*(\[\d+\])?)+', path):
            raise UserError(self.env._("Invalid element path: %s", path))
        nodes = tree.xpath(path)
        if len(nodes) != 1:
            raise UserError(self.env._("The view changed in the meantime, please reload the editor."))
        return nodes[0]

    @api.model
    def _get_node_xpath(self, node):
        """ Return an expression locating ``node``, anchored on its name or on
        the one of its closest named ancestor, on its position otherwise. """
        tree = node.getroottree()
        path = tree.getpath(node)
        # the closer the named anchor, the less the expression depends on
        # the layout of a view its module is free to reorganise
        for anchor in (node, *node.iterancestors()):
            name = anchor.get('name')
            if name and XML_NAME_RE.match(name):
                expr = f"//{anchor.tag}[@name='{name}']"
                if len(tree.xpath(expr)) == 1:
                    return expr + path[len(tree.getpath(anchor)):]
        return path

    @api.model
    def _prepare_spec(self, Model, tree, operation):
        """ Return the inheritance spec of ``operation`` and its description. """
        op = operation.get('op')
        target = operation['target_node']
        if target.getroottree().getroot() is not tree and target is not tree:
            raise UserError(self.env._("The element was removed by a previous change."))
        expr = self._get_node_xpath(target)
        _ = self.env._

        if op == 'add':
            position = self._check_position(operation.get('position'))
            node_values = dict(operation.get('node') or {})
            new_field = operation.get('new_field')
            if new_field:
                field = self.env['studio.field.manager']._create_field(Model._name, new_field)
                node_values = self._set_new_field_name(node_values, field.name)
            node = self._build_node(node_values)
            spec = E.xpath(node, expr=expr, position=position)
            return spec, _("%s added", self._get_node_label(Model, node))

        if op == 'move':
            position = self._check_position(operation.get('position'))
            source = operation['source_node']
            if source is tree:
                raise UserError(_("The view itself cannot be moved."))
            if target is source or any(ancestor is source for ancestor in target.iterancestors()):
                raise UserError(_("An element cannot be moved into itself."))
            spec = E.xpath(
                E.xpath(expr=self._get_node_xpath(source), position='move'),
                expr=expr, position=position,
            )
            return spec, _("%s moved", self._get_node_label(Model, source))

        if op == 'remove':
            if target is tree:
                raise UserError(_("The view itself cannot be removed."))
            return E.xpath(expr=expr, position='replace'), _("%s removed", self._get_node_label(Model, target))

        if op == 'set':
            attrs = operation.get('attrs') or {}
            if not attrs:
                raise UserError(_("There is nothing to change."))
            spec = E.xpath(expr=expr, position='attributes')
            for name, value in attrs.items():
                self._check_xml_name(name)
                attribute = E.attribute(name=name)
                if value not in (None, False, ''):
                    attribute.text = str(value)
                spec.append(attribute)
            return spec, _("%s updated", self._get_node_label(Model, target))

        raise UserError(_("Unknown operation: %s", op))

    @api.model
    def _set_new_field_name(self, values, name):
        """ Return ``values`` with ``name`` set on its first unnamed field node. """
        values = dict(values)
        if values.get('tag') == 'field' and not (values.get('attrs') or {}).get('name'):
            values['attrs'] = {**(values.get('attrs') or {}), 'name': name}
            return values
        children = list(values.get('children') or [])
        for index, child in enumerate(children):
            named = self._set_new_field_name(child, name)
            if named != child:
                children[index] = named
                values['children'] = children
                break
        return values

    @api.model
    def _check_position(self, position):
        if position not in POSITIONS:
            raise UserError(self.env._("Invalid position: %s", position))
        return position

    @api.model
    def _check_xml_name(self, name):
        if not isinstance(name, str) or not XML_NAME_RE.match(name):
            raise UserError(self.env._("Invalid name: %s", name))

    @api.model
    def _build_node(self, values):
        """ Build an element from ``{'tag', 'attrs', 'text', 'children'}``. """
        tag = values.get('tag')
        self._check_xml_name(tag)
        node = etree.Element(tag)
        for name, value in (values.get('attrs') or {}).items():
            self._check_xml_name(name)
            if value not in (None, False, ''):
                node.set(name, str(value))
        if values.get('text'):
            node.text = str(values['text'])
        for child in values.get('children') or []:
            node.append(self._build_node(child))
        return node

    @api.model
    def _get_node_label(self, Model, node):
        """ Return a readable name for ``node``, used in the change history. """
        if node.get('string'):
            return node.get('string')
        # read the registry again: the field may just have been created
        fields = self.env[Model._name]._fields
        if node.tag == 'field' and node.get('name') in fields:
            return fields[node.get('name')]._description_string(self.env)
        return node.get('name') or node.tag.capitalize()
