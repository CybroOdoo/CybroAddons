import io
import zipfile

from lxml import etree, html
from lxml.builder import E

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

from ..models.studio_report_builder import REPORT_KEY_PREFIX

FIELD_PROPERTIES = (
    'field_description', 'help', 'ttype', 'required', 'readonly', 'copied', 'store', 'relation',
    'relation_field', 'on_delete', 'related', 'domain', 'currency_field', 'relation_table',
    'column1', 'column2',
)
# create the fields other fields rely on first
FIELD_TYPE_ORDER = {'monetary': 1, 'one2many': 2, 'many2many': 2}
IGNORED_MODULES = ('__export__', '__custom__', '__import__')


class StudioExport(models.TransientModel):
    _name = 'studio.export'
    _description = "Export Studio Customisations"

    module_name = fields.Char(string="Technical Name", required=True, default='studio_customizations')
    name = fields.Char(string="Module Title", required=True, default="Studio Customisations")
    data = fields.Binary(string="Module", readonly=True, attachment=False)
    filename = fields.Char(readonly=True)
    skipped = fields.Text(string="Not Exported", readonly=True)

    def action_export(self):
        """ Build the module archive and offer it for download. """
        self.ensure_one()
        self.env['studio.community.mixin']._check_studio_access()
        if not self.module_name.isidentifier() or not self.module_name.islower():
            raise UserError(self.env._("The technical name must be lowercase letters, digits and underscores."))
        exporter = _ModuleExporter(self.env, self.module_name)
        records_xml = exporter.build()
        if not len(records_xml):
            raise UserError(self.env._("There is no customisation to export yet."))
        manifest = {
            'name': self.name,
            'version': '1.0.0',
            'category': 'Customizations',
            'summary': "Customisations exported from Studio for Community",
            'depends': sorted(exporter.depends) or ['base'],
            'data': ['data/studio_customizations.xml'],
            'license': 'LGPL-3',
        }
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as module_zip:
            module_zip.writestr(f'{self.module_name}/__init__.py', '')
            module_zip.writestr(f'{self.module_name}/__manifest__.py', _format_manifest(manifest))
            module_zip.writestr(
                f'{self.module_name}/data/studio_customizations.xml',
                etree.tostring(records_xml, pretty_print=True, xml_declaration=True, encoding='utf-8'),
            )
        self.write({
            'data': BinaryBytes(archive.getvalue(), filename=f'{self.module_name}.zip'),
            'filename': f'{self.module_name}.zip',
            'skipped': '\n'.join(exporter.skipped),
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


def _format_manifest(manifest):
    lines = ['{']
    lines.extend(f'    {key!r}: {value!r},' for key, value in manifest.items())
    lines.append('}')
    return '\n'.join(lines) + '\n'


class _ModuleExporter:
    """ Serialise the customisations of a database as XML data records. """

    def __init__(self, env, module_name):
        self.env = env
        self.module_name = module_name
        self.local_ids = {}  # (model name, record id) -> xml id in the exported module
        self.depends = set()
        self.skipped = []
        self.root = E.odoo()

    # -- references ----------------------------------------------------

    def _register(self, record, xml_id):
        self.local_ids[record._name, record.id] = xml_id
        return xml_id

    def _ref(self, record):
        """ Return the xml id to reference ``record`` with, or None. """
        local_id = self.local_ids.get((record._name, record.id))
        if local_id:
            return local_id
        for xml_id in record._get_external_ids().get(record.id, ()):
            module = xml_id.split('.')[0]
            if module not in IGNORED_MODULES:
                self.depends.add(module)
                return xml_id
        return None

    def _skip(self, record, reason):
        self.skipped.append(f"{record._description}: {record.display_name} ({reason})")

    def _add(self, record_node):
        self.root.append(record_node)

    @staticmethod
    def _value(name, value):
        if isinstance(value, bool):
            return E.field(name=name, eval=str(value))
        return E.field(str(value), name=name)

    # -- build ---------------------------------------------------------

    def build(self):
        self._export_models_and_fields()
        self._export_access()
        self._export_views()
        self._export_actions()
        self._export_menus()
        self._export_reports()
        return self.root

    def _export_models_and_fields(self):
        IrModel = self.env['ir.model']
        custom_models = IrModel.search([('state', '=', 'manual')], order='id')
        has_mail = 'is_mail_thread' in IrModel._fields
        for model in custom_models:
            xml_id = self._register(model, f"model_{model.model.replace('.', '_')}")
            node = E.record(
                self._value('name', model.name),
                self._value('model', model.model),
                E.field(name='field_id', eval='[]'),
                id=xml_id, model='ir.model',
            )
            if has_mail and model.is_mail_thread:
                node.append(self._value('is_mail_thread', True))
            if has_mail and model.is_mail_activity:
                node.append(self._value('is_mail_activity', True))
            self._add(node)

        custom_fields = self.env['ir.model.fields'].search([('state', '=', 'manual')], order='id')
        custom_fields = custom_fields.sorted(
            lambda field: (bool(field.related), FIELD_TYPE_ORDER.get(field.ttype, 0), field.id),
        )
        for field in custom_fields:
            model_ref = self._ref(field.model_id)
            if not model_ref:
                self._skip(field, "its model has no external identifier")
                continue
            xml_id = self._register(field, f"field_{field.model.replace('.', '_')}__{field.name}")
            node = E.record(
                self._value('name', field.name),
                E.field(name='model_id', ref=model_ref),
                id=xml_id, model='ir.model.fields',
            )
            for name in FIELD_PROPERTIES:
                value = field[name]
                if value or isinstance(value, bool) and name in ('store', 'copied'):
                    node.append(self._value(name, value))
            self._add(node)
            for option in field.selection_ids:
                self._add(E.record(
                    E.field(name='field_id', ref=xml_id),
                    self._value('value', option.value),
                    self._value('name', option.name),
                    self._value('sequence', option.sequence),
                    id=f'{xml_id}__{option.id}', model='ir.model.fields.selection',
                ))

        # database-wide defaults of the custom fields, e.g. records are active
        defaults = self.env['ir.default'].search([
            ('field_id', 'in', custom_fields.ids), ('user_id', '=', False),
            ('company_id', '=', False), ('condition', '=', False),
        ], order='id')
        for default in defaults:
            field_ref = self._ref(default.field_id)
            if field_ref:
                self._add(E.record(
                    E.field(name='field_id', ref=field_ref),
                    self._value('json_value', default.json_value),
                    id=f'default_{default.id}', model='ir.default',
                ))

        # the ordering may rely on custom fields: set it once they exist
        for model in custom_models.filtered(lambda model: model.order != 'id'):
            self._add(E.record(
                self._value('order', model.order),
                id=self.local_ids['ir.model', model.id], model='ir.model',
            ))

    def _export_access(self):
        accesses = self.env['ir.access'].search([], order='id').filtered(lambda a: not a.is_standard)
        for access in accesses:
            model_ref = self._ref(access.model_id)
            group_ref = self._ref(access.group_id) if access.group_id else None
            if not model_ref or (access.group_id and not group_ref):
                self._skip(access, "its model or group has no external identifier")
                continue
            node = E.record(
                self._value('name', access.name),
                E.field(name='model_id', ref=model_ref),
                self._value('operation', access.operation),
                id=self._register(access, f'access_{access.id}'), model='ir.access',
            )
            if group_ref:
                node.append(E.field(name='group_id', ref=group_ref))
            if access.domain:
                node.append(self._value('domain', access.domain))
            self._add(node)

    def _export_views(self):
        View = self.env['ir.ui.view'].with_context(lang=None)
        custom_model_names = self.env['ir.model'].search([('state', '=', 'manual')]).mapped('model')
        studio_report_keys = self.env['ir.actions.report'].search([
            ('report_name', '=like', f'{REPORT_KEY_PREFIX}%'),
        ]).mapped('report_name')
        views = View.search([
            '|', '|',
            ('is_studio_view', '=', True),
            ('model', 'in', custom_model_names),
            ('key', 'in', studio_report_keys),
        ], order='id')
        # parents first
        views = views.sorted(lambda view: (view.mode == 'extension', view.id))
        for view in views:
            if self._ref(view):
                continue  # defined by a module
            arch_node = etree.fromstring(view.arch)
            if (
                view.is_studio_view
                and arch_node.tag == 'data'
                and not len(arch_node)
                and not (arch_node.text or '').strip()
            ):
                continue
            node = E.record(
                self._value('name', view.name),
                self._value('type', view.type),
                id=self._register(view, f'view_{view.id}'), model='ir.ui.view',
            )
            if view.model:
                node.append(self._value('model', view.model))
                self._ref(self.env['ir.model']._get(view.model))
            if view.key:
                node.append(self._value('key', view.key))
            if view.inherit_id:
                parent_ref = self._ref(view.inherit_id)
                if not parent_ref:
                    del self.local_ids['ir.ui.view', view.id]
                    self._skip(view, "its parent view has no external identifier")
                    continue
                node.append(E.field(name='inherit_id', ref=parent_ref))
                node.append(self._value('mode', view.mode))
                node.append(self._value('priority', view.priority))
            arch = E.field(name='arch', type='xml')
            arch.append(arch_node)
            node.append(arch)
            self._add(node)

    def _export_actions(self):
        actions = self.env['ir.actions.act_window'].search([], order='id')
        xml_ids = actions._get_external_ids()
        for action in actions:
            if xml_ids.get(action.id):
                continue
            node = E.record(
                self._value('name', action.name),
                self._value('res_model', action.res_model),
                self._value('view_mode', action.view_mode),
                id=self._register(action, f'action_{action.id}'), model='ir.actions.act_window',
            )
            if action.domain:
                node.append(self._value('domain', action.domain))
            if action.context and action.context != '{}':
                node.append(self._value('context', action.context))
            if action.help:
                # the help is HTML: export its elements, not its escaped source
                help_node = E.field(name='help', type='html')
                help_node.extend(html.fragments_fromstring(action.help, no_leading_text=True))
                node.append(help_node)
            if action.limit and action.limit != 80:
                node.append(self._value('limit', action.limit))
            self._ref(self.env['ir.model']._get(action.res_model))
            self._add(node)

    def _export_menus(self):
        Menu = self.env['ir.ui.menu']
        menus = Menu.search([], order='parent_path')
        xml_ids = menus._get_external_ids()
        for menu in menus:
            if xml_ids.get(menu.id):
                continue
            attrs = {
                'id': f'menu_{menu.id}',
                'name': menu.name,
                'sequence': str(menu.sequence),
            }
            if menu.parent_id:
                parent_ref = self._ref(menu.parent_id)
                if not parent_ref:
                    self._skip(menu, "its parent menu has no external identifier")
                    continue
                attrs['parent'] = parent_ref
            if menu.action:
                action_ref = self._ref(menu.action)
                if not action_ref:
                    self._skip(menu, "its action has no external identifier")
                    continue
                attrs['action'] = action_ref
            if menu.web_icon:
                attrs['web_icon'] = menu.web_icon
            self._register(menu, attrs['id'])
            self._add(E.menuitem(**attrs))

    def _export_reports(self):
        reports = self.env['ir.actions.report'].search(
            [('report_name', '=like', f'{REPORT_KEY_PREFIX}%')], order='id',
        )
        for report in reports:
            model_ref = self._ref(self.env['ir.model']._get(report.model))
            if not model_ref:
                self._skip(report, "its model has no external identifier")
                continue
            self.depends.add('web')
            self._add(E.record(
                self._value('name', report.name),
                self._value('model', report.model),
                self._value('report_type', report.report_type),
                self._value('report_name', report.report_name),
                E.field(name='binding_model_id', ref=model_ref),
                self._value('binding_type', 'report'),
                id=f'report_{report.id}', model='ir.actions.report',
            ))
