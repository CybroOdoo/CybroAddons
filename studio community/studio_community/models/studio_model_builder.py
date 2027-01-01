import re

from lxml import etree
from lxml.builder import E

from odoo import Command, api, models
from odoo.exceptions import UserError

from .studio_report_builder import REPORT_KEY_PREFIX

FEATURES = (
    'active', 'sequence', 'stage', 'priority', 'user', 'partner', 'company', 'date', 'value',
    'notes', 'chatter',
)


class StudioModelBuilder(models.AbstractModel):
    _name = 'studio.model.builder'
    _inherit = ['studio.community.mixin']
    _description = "Studio Model Builder"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @api.model
    def get_home_data(self):
        """ Return what the Studio home screen needs besides the menus. """
        self._check_studio_access()
        return {
            'has_mail': 'is_mail_thread' in self.env['ir.model']._fields,
            'has_automation': 'base.automation' in self.env,
            'changes': self.env['studio.customization'].get_recent_changes(6),
            'change_count': self.env['studio.customization'].search_count([]),
        }

    @api.model
    def get_custom_models(self):
        """ Return the models created from the interface, for the models screen. """
        self._check_studio_access()
        custom_models = self.env['ir.model'].search([('state', '=', 'manual')], order='name')
        return [{
            'id': model.id,
            'model': model.model,
            'name': model.name,
            'field_count': len(model.field_id),
            'record_count': model.count,
        } for model in custom_models]

    @api.model
    def create_model(self, values):
        """ Create a model with its views, access rights, action and menu.

        :param dict values: ``name``, optional ``features`` and
            ``parent_menu_id``
        :return: the model name, action id and menu id
        """
        self._check_studio_access()
        result = self._create_model(values)
        self._log_studio_change(
            'model', self.env._("Model %s created", values.get('name')), model=result['model'],
        )
        return result

    @api.model
    def create_app(self, values):
        """ Create an app: a root menu with an icon and its first model. """
        self._check_studio_access()
        name = (values.get('name') or '').strip()
        if not name:
            raise UserError(self.env._("An app needs a name."))
        root_menu = self.env['ir.ui.menu'].create({
            'name': name,
            'web_icon': self._prepare_web_icon(values.get('icon') or {}),
            'sequence': 200,
        })
        result = self._create_model({
            'name': values.get('model_name') or name,
            'features': values.get('features') or [],
            'parent_menu_id': root_menu.id,
        })
        root_menu.action = f"ir.actions.act_window,{result['action_id']}"
        self._log_studio_change('model', self.env._("App %s created", name), model=result['model'])
        return {**result, 'menu_id': root_menu.id}

    @api.model
    def delete_model(self, model):
        """ Delete a custom model with its records, views, actions and menus. """
        self._check_studio_access()
        ir_model = self.env['ir.model']._get(model)
        if not ir_model or ir_model.state != 'manual':
            raise UserError(self.env._("Only models created from the interface can be deleted."))
        name = ir_model.name
        actions = self.env['ir.actions.act_window'].search([('res_model', '=', model)])
        if actions:
            menus = self.env['ir.ui.menu'].with_context(active_test=False).search([
                ('action', 'in', [f'ir.actions.act_window,{action.id}' for action in actions]),
            ])
            # deleting a menu promotes its submenus to apps: keep the ones
            # other entries hang from, they only stop opening the model
            parents = self.env['ir.ui.menu'].with_context(active_test=False).search([
                ('parent_id', 'in', menus.ids), ('id', 'not in', menus.ids),
            ]).parent_id
            parents.action = False
            (menus - parents).unlink()
            actions.unlink()
        reports = self.env['ir.actions.report'].search([
            ('model', '=', model),
            ('report_name', '=like', f'{REPORT_KEY_PREFIX}%'),
        ])
        if reports:
            self.env['ir.ui.view'].with_context(active_test=False).search([
                ('key', 'in', reports.mapped('report_name')),
                ('type', '=', 'qweb'),
            ]).unlink()
            reports.unlink()
        self.env['ir.ui.view'].with_context(active_test=False).search([('model', '=', model)]).unlink()
        ir_model.unlink()
        self._log_studio_change('model', self.env._("Model %s deleted", name))
        return True

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _prepare_web_icon(self, icon):
        """ Return the ``web_icon`` of a built icon: ``icon,color,background``. """
        parts = [
            icon.get('name') or 'apps',
            icon.get('color') or '#FFFFFF',
            icon.get('background') or '#0F766E',
        ]
        if any(not re.fullmatch(r'[\w#\-]+', part) for part in parts):
            raise UserError(self.env._("Invalid app icon."))
        return ','.join(parts)

    @api.model
    def _get_unique_model_name(self, name):
        slug = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')[:40] or 'model'
        base_name = f'x_{slug}'
        candidate, index = base_name, 1
        while candidate in self.env:
            index += 1
            candidate = f'{base_name}_{index}'
        return candidate

    @api.model
    def _create_model(self, values):
        name = (values.get('name') or '').strip()
        if not name:
            raise UserError(self.env._("A model needs a name."))
        features = [feature for feature in values.get('features') or [] if feature in FEATURES]
        has_mail = 'is_mail_thread' in self.env['ir.model']._fields
        if 'chatter' in features and not has_mail:
            features.remove('chatter')
        model_name = self._get_unique_model_name(name)

        model_vals = {
            'name': name,
            'model': model_name,
            'field_id': [Command.create(vals) for vals in self._prepare_field_vals(features)],
        }
        if 'sequence' in features:
            model_vals['order'] = 'x_sequence asc, id asc'
        if 'chatter' in features:
            model_vals.update(is_mail_thread=True, is_mail_activity=True)
        ir_model = self.env['ir.model'].create(model_vals)
        # access comes first: setting a default checks the rights on the model
        self.env['ir.access'].create(self._prepare_access_vals(ir_model, features))

        IrDefault = self.env['ir.default']
        if 'active' in features:
            IrDefault.set(model_name, 'x_active', True)
        if 'stage' in features:
            IrDefault.set(model_name, 'x_stage', 'new')
        if 'priority' in features:
            IrDefault.set(model_name, 'x_priority', '0')

        View = self.env['ir.ui.view'].with_context(lang=None)
        View.create([{
            'name': f'{model_name}.view.{view_type}',
            'model': model_name,
            'type': view_type,
            'arch': etree.tostring(arch, encoding='unicode'),
        } for view_type, arch in self._prepare_view_archs(name, features).items()])

        view_modes = ['list', 'form']
        if 'stage' in features:
            view_modes.insert(0, 'kanban')
        action = self.env['ir.actions.act_window'].create({
            'name': name,
            'res_model': model_name,
            'view_mode': ','.join(view_modes),
        })
        menu = self.env['ir.ui.menu'].create({
            'name': name,
            'parent_id': values.get('parent_menu_id') or False,
            'action': f'ir.actions.act_window,{action.id}',
            'sequence': 10,
        })
        return {'model': model_name, 'action_id': action.id, 'menu_id': menu.id}

    @api.model
    def _prepare_field_vals(self, features):
        _ = self.env._
        fields_vals = [{
            'name': 'x_name', 'field_description': _("Name"), 'ttype': 'char',
            'required': True, 'copied': True,
        }]
        if 'active' in features:
            fields_vals.append({'name': 'x_active', 'field_description': _("Active"), 'ttype': 'boolean'})
        if 'sequence' in features:
            fields_vals.append({'name': 'x_sequence', 'field_description': _("Sequence"), 'ttype': 'integer'})
        if 'stage' in features:
            fields_vals.append({
                'name': 'x_stage', 'field_description': _("Stage"), 'ttype': 'selection',
                'copied': False,
                'selection_ids': [
                    Command.create({'value': 'new', 'name': _("New"), 'sequence': 1}),
                    Command.create({'value': 'in_progress', 'name': _("In Progress"), 'sequence': 2}),
                    Command.create({'value': 'done', 'name': _("Done"), 'sequence': 3}),
                ],
            })
        if 'priority' in features:
            fields_vals.append({
                'name': 'x_priority', 'field_description': _("Priority"), 'ttype': 'selection',
                'selection_ids': [
                    Command.create({'value': '0', 'name': _("Normal"), 'sequence': 1}),
                    Command.create({'value': '1', 'name': _("High"), 'sequence': 2}),
                ],
            })
        if 'user' in features:
            fields_vals.append({
                'name': 'x_user_id', 'field_description': _("Responsible"), 'ttype': 'many2one',
                'relation': 'res.users', 'on_delete': 'set null',
            })
        if 'partner' in features:
            fields_vals.append({
                'name': 'x_partner_id', 'field_description': _("Contact"), 'ttype': 'many2one',
                'relation': 'res.partner', 'on_delete': 'set null',
            })
        if 'company' in features:
            fields_vals.append({
                'name': 'x_company_id', 'field_description': _("Company"), 'ttype': 'many2one',
                'relation': 'res.company', 'on_delete': 'set null',
            })
        if 'date' in features:
            fields_vals.append({'name': 'x_date', 'field_description': _("Date"), 'ttype': 'date'})
        if 'value' in features:
            fields_vals.append({
                'name': 'x_currency_id', 'field_description': _("Currency"), 'ttype': 'many2one',
                'relation': 'res.currency', 'on_delete': 'set null',
            })
            fields_vals.append({
                'name': 'x_amount', 'field_description': _("Amount"), 'ttype': 'monetary',
                'currency_field': 'x_currency_id',
            })
        if 'notes' in features:
            fields_vals.append({'name': 'x_notes', 'field_description': _("Notes"), 'ttype': 'html'})
        return fields_vals

    @api.model
    def _prepare_access_vals(self, ir_model, features):
        access_vals = [{
            'name': f'{ir_model.model} user',
            'model_id': ir_model.id,
            'group_id': self.env.ref('base.group_user').id,
            'operation': 'crud',
        }]
        if 'company' in features:
            access_vals.append({
                'name': f'{ir_model.model} multi-company',
                'model_id': ir_model.id,
                'operation': 'crud',
                'domain': "[('x_company_id', 'in', company_ids + [False])]",
            })
        return access_vals

    @api.model
    def _prepare_view_archs(self, name, features):
        """ Return the architectures of the default views, keyed by view type. """
        def field(field_name, **attrs):
            return E.field(name=field_name, **attrs)

        left = E.group()
        right = E.group()
        if 'partner' in features:
            left.append(field('x_partner_id'))
        if 'user' in features:
            left.append(field('x_user_id'))
        if 'priority' in features:
            left.append(field('x_priority', widget='priority'))
        if 'date' in features:
            right.append(field('x_date'))
        if 'value' in features:
            right.append(field('x_currency_id', invisible='1'))
            right.append(field('x_amount'))
        if 'company' in features:
            right.append(field('x_company_id', groups='base.group_multi_company'))
        if 'sequence' in features:
            right.append(field('x_sequence', invisible='1'))

        sheet = E.sheet()
        if 'active' in features:
            sheet.append(field('x_active', invisible='1'))
            sheet.append(E.widget(
                name='web_ribbon', title=self.env._("Archived"), bg_color='text-bg-danger',
                invisible='x_active',
            ))
        sheet.append(E.div(
            E.h1(field('x_name', placeholder=self.env._("Name"))),
            {'class': 'oe_title', 'name': 'title'},
        ))
        sheet.append(E.group(left, right, name='main'))
        if 'notes' in features:
            sheet.append(E.notebook(
                E.page(field('x_notes', nolabel='1'), string=self.env._("Notes"), name='notes'),
                name='pages',
            ))
        form = E.form()
        if 'stage' in features:
            form.append(E.header(field('x_stage', widget='statusbar', options="{'clickable': '1'}")))
        form.append(sheet)
        if 'chatter' in features:
            form.append(E.chatter())

        list_view = E.list()
        if 'sequence' in features:
            list_view.append(field('x_sequence', widget='handle'))
        list_view.append(field('x_name'))
        for feature, field_name, attrs in (
            ('partner', 'x_partner_id', {}),
            ('user', 'x_user_id', {'widget': 'many2one_avatar'}),
            ('date', 'x_date', {}),
            ('value', 'x_currency_id', {'column_invisible': '1'}),
            ('value', 'x_amount', {'sum': self.env._("Total")}),
            ('stage', 'x_stage', {'widget': 'badge'}),
            ('company', 'x_company_id', {'groups': 'base.group_multi_company', 'optional': 'hide'}),
        ):
            if feature in features:
                list_view.append(field(field_name, **attrs))

        search = E.search(field('x_name'))
        for feature, field_name in (('partner', 'x_partner_id'), ('user', 'x_user_id')):
            if feature in features:
                search.append(field(field_name))
        if 'active' in features:
            search.append(E.filter(
                name='archived', string=self.env._("Archived"), domain="[('x_active', '=', False)]",
            ))
        groupable = [
            (feature, field_name, label) for feature, field_name, label in (
                ('stage', 'x_stage', self.env._("Stage")),
                ('user', 'x_user_id', self.env._("Responsible")),
                ('partner', 'x_partner_id', self.env._("Contact")),
            ) if feature in features
        ]
        if groupable:
            search.append(E.group(*[
                E.filter(name=f'group_by_{field_name}', string=label, context=f"{{'group_by': '{field_name}'}}")
                for _feature, field_name, label in groupable
            ]))

        archs = {'form': form, 'list': list_view, 'search': search}
        if 'stage' in features:
            card = E.t({'t-name': 'card'}, field('x_name', **{'class': 'fw-bold fs-5'}))
            for feature, field_name in (('partner', 'x_partner_id'), ('date', 'x_date'), ('value', 'x_amount')):
                if feature in features:
                    card.append(field(field_name))
            kanban = E.kanban(E.templates(card), default_group_by='x_stage')
            if 'value' in features:
                kanban.insert(0, field('x_currency_id'))
            archs['kanban'] = kanban
        return archs
