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
from odoo import fields, models
from odoo.exceptions import UserError

EXPORT_FORMAT = 'workflow_automation_studio'
EXPORT_VERSION = 1

AUTOMATION_FIELDS = (
    'name', 'description', 'trigger', 'trg_selection_field_id', 'trg_field_ref',
    'trg_date_id', 'trg_date_range', 'trg_date_range_mode', 'trg_date_range_type',
    'trg_date_calendar_id', 'trigger_field_ids', 'filter_pre_domain', 'filter_domain',
    'record_getter', 'log_webhook_calls',
    'workflow_call_only', 'workflow_allow_reentry', 'workflow_error_policy',
)
STEP_FIELDS = {
    'condition': ('name', 'condition_domain'),
    'wait': ('name', 'condition_domain', 'delay_amount', 'delay_unit'),
    'delay': ('name', 'delay_amount', 'delay_unit'),
    'loop': ('name', 'loop_field_id', 'loop_domain', 'loop_limit'),
    'search': ('name', 'search_model_id', 'search_link_field_id', 'search_match_field_id',
               'search_skip_self', 'search_domain', 'loop_limit'),
}
# Fields tying the records found by a step to its own record.
SEARCH_LINK_FIELDS = ('search_link_field_id', 'search_match_field_id')
# Fields of a server action that describe where it lives rather than what it does.
ACTION_SKIPPED_FIELDS = {
    'id', 'type', 'usage', 'path', 'xml_id', 'model_id', 'parent_id', 'child_ids', 'sequence',
    'base_automation_id', 'workflow_automation_id',
    'binding_model_id', 'binding_type', 'binding_view_types',
    *models.MAGIC_COLUMNS,
}
ACTION_SKIPPED_TYPES = ('one2many', 'binary', 'image', 'json')


class BaseAutomation(models.Model):
    """Export workflows to a JSON file and create workflows from it.

    Database ids mean nothing in another database: records are referred to by
    model and field names, by XML id or, failing that, by their name.
    """
    _inherit = 'base.automation'

    def action_workflow_export(self):
        """Download the workflows as one JSON file."""
        workflows = self.filtered('is_workflow')
        if not workflows:
            raise UserError(self.env._("Select at least one workflow to export."))
        workflows.check_access('read')
        ids = ','.join(map(str, workflows.ids))
        return {
            'type': 'ir.actions.act_url',
            'url': f'/workflow_automation_studio/export?ids={ids}',
            'target': 'download',
        }

    # ------------------------------------------------------------
    # Export
    # ------------------------------------------------------------

    def _workflow_export_data(self):
        return {
            'format': EXPORT_FORMAT,
            'version': EXPORT_VERSION,
            'workflows': [workflow._workflow_export_one() for workflow in self],
        }

    def _workflow_export_one(self):
        self.ensure_one()
        children = self.workflow_step_ids.sorted(lambda s: (s.sequence, s.id)).grouped(
            lambda s: s._workflow_get_location()
        )

        def export_steps(location):
            return [export_step(step) for step in children.get(location, [])]

        def export_step(step):
            values = {
                'type': step.step_type,
                **self._workflow_export_fields(step, STEP_FIELDS.get(step.step_type, ('name',))),
            }
            if step.step_type == 'action' and step.action_id:
                values['action'] = self._workflow_export_action(step.action_id)
            if step.step_type == 'call' and step.called_automation_id:
                values['called_workflow'] = step.called_automation_id.name
            if step.step_type == 'switch':
                values['cases'] = [{
                    'name': case.name,
                    'domain': case.domain,
                    'steps': export_steps((step.id, 'case', case.id)),
                } for case in step.case_ids]
            values['branches'] = {
                branch['branch']: export_steps((step.id, branch['branch'], False))
                for branch in step._workflow_get_branches() if branch['branch'] != 'case'
            }
            return values

        return {
            'model': self.model_name,
            **self._workflow_export_fields(self, AUTOMATION_FIELDS),
            'steps': export_steps((False, False, False)),
        }

    def _workflow_export_action(self, action):
        names = [
            name for name, field in action._fields.items()
            if field.store and name not in ACTION_SKIPPED_FIELDS and field.type not in ACTION_SKIPPED_TYPES
            and not (field.compute and field.readonly)
        ]
        values = self._workflow_export_fields(action, names)
        if action.child_ids:
            values['children'] = [self._workflow_export_action(child) for child in action.child_ids]
        return values

    def _workflow_export_fields(self, record, names):
        """Values of ``record`` that differ from an empty value."""
        values = {}
        for name in names:
            field = record._fields.get(name)
            value = record[name] if field else False
            if not field or value is None or value == '' or (value is False and field.type != 'boolean'):
                continue
            match field.type:
                case 'many2one' | 'reference':
                    if value:
                        values[name] = self._workflow_export_ref(value)
                case 'many2one_reference':
                    target = self.env[record[field.model_field]].browse(value).exists() \
                        if value and record[field.model_field] else None
                    if target:
                        values[name] = self._workflow_export_ref(target)
                case 'many2many':
                    if value:
                        values[name] = [self._workflow_export_ref(target) for target in value]
                case 'boolean' | 'integer' | 'float':
                    values[name] = value
                case _:
                    values[name] = field.to_string(value) if field.type in ('date', 'datetime') else str(value)
        return values

    def _workflow_export_ref(self, record):
        record = record.sudo()
        if record._name == 'ir.model':
            return {'model': 'ir.model', 'name': record.model}
        if record._name == 'ir.model.fields':
            return {'model': 'ir.model.fields', 'name': record.name, 'of': record.model}
        ref = {'model': record._name, 'name': record.display_name}
        xml_id = record.get_external_id()[record.id]
        if xml_id and not xml_id.startswith('__'):
            ref['xml_id'] = xml_id
        return ref

    # ------------------------------------------------------------
    # Import
    # ------------------------------------------------------------

    def _workflow_import_data(self, data):
        """Create archived workflows from exported data.

        :return: tuple ``(workflows, notes)``; the notes list what could not be
            found in this database and must be completed by hand
        """
        if not isinstance(data, dict) or data.get('format') != EXPORT_FORMAT \
                or not isinstance(data.get('workflows'), list):
            raise UserError(self.env._("This file was not exported from Workflow Studio."))
        if data.get('version') != EXPORT_VERSION:
            raise UserError(self.env._("This file comes from a newer version of Workflow Studio. Update the app first."))
        missing = sorted({
            workflow['model'] for workflow in data['workflows'] if workflow['model'] not in self.env
        })
        if missing:
            raise UserError(self.env._(
                "Install the apps that provide these models first: %(models)s", models=", ".join(missing),
            ))
        notes, calls = [], []
        workflows = self.browse()
        for values in data['workflows']:
            workflows |= self._workflow_import_one(values, notes, calls)
        # Workflows of the same file can call each other: link them at the end.
        for step, name in calls:
            domain = [
                ('name', '=', name), ('is_workflow', '=', True), ('workflow_is_template', '=', False),
                ('model_id', '=', step.model_id.id), ('id', '!=', step.automation_id.id),
            ]
            called = workflows.filtered_domain(domain)[:1] \
                or self.with_context(active_test=False).search(domain, limit=1)
            step.called_automation_id = called
            if not called:
                notes.append(self.env._(
                    "%(workflow)s: the workflow \"%(name)s\" to call was not found.",
                    workflow=step.automation_id.name, name=name,
                ))
        return workflows, notes

    def _workflow_import_one(self, values, notes, calls):
        model = self.env['ir.model']._get(values['model'])
        label = values.get('name') or model.name
        workflow = self.create({
            'model_id': model.id,
            'is_workflow': True,
            'active': False,
            **self._workflow_import_fields(self, values, AUTOMATION_FIELDS, label, notes),
        })

        def import_steps(steps, model, **location):
            for position, step_values in enumerate(steps, start=1):
                import_step(step_values, model, position * 10, location)

        def import_step(step_values, model, sequence, location):
            step_type = step_values['type']
            vals = {
                'automation_id': workflow.id,
                'step_type': step_type,
                'sequence': sequence,
                **location,
                **self._workflow_import_fields(
                    self.env['workflow.studio.step'], step_values, STEP_FIELDS.get(step_type, ('name',)), label, notes,
                ),
            }
            if any(name in step_values and not vals.get(name) for name in SEARCH_LINK_FIELDS):
                # Without its link, the step would go through unrelated records.
                vals['search_domain'] = "[(0, '=', 1)]"
            if step_values.get('action') and model:
                vals['action_id'] = self._workflow_import_action(step_values['action'], model, label, notes, {
                    'usage': 'workflow_studio',
                    'workflow_automation_id': workflow.id,
                }).id
            step = self.env['workflow.studio.step'].create(vals)
            if step_values.get('called_workflow'):
                calls.append((step, step_values['called_workflow']))
            for position, case_values in enumerate(step_values.get('cases', []), start=1):
                case = self.env['workflow.studio.step.case'].create({
                    'step_id': step.id,
                    'sequence': position,
                    'name': case_values['name'],
                    'domain': case_values['domain'],
                })
                import_steps(case_values['steps'], model, parent_id=step.id, branch='case', case_id=case.id)
            branch_models = {
                branch['branch']: self.env['ir.model'].browse(branch['model_id'])
                for branch in step._workflow_get_branches()
            }
            for branch, steps in step_values.get('branches', {}).items():
                import_steps(steps, branch_models.get(branch, model), parent_id=step.id, branch=branch)

        import_steps(values.get('steps', []), model)
        return workflow

    def _workflow_import_action(self, values, model, label, notes, extra):
        Action = self.env['ir.actions.server']
        names = [
            name for name, field in Action._fields.items()
            if name not in ACTION_SKIPPED_FIELDS and field.type not in ACTION_SKIPPED_TYPES
        ]
        states = dict(Action._fields['state']._description_selection(self.env))
        if values.get('state') not in states:
            raise UserError(self.env._(
                "The action \"%(action)s\" needs an app that is not installed (action type: %(type)s).",
                action=values.get('name'), type=values.get('state'),
            ))
        action = Action.create({
            **self._workflow_import_fields(Action, values, names, label, notes),
            'model_id': model.id,
            **extra,
        })
        for child in values.get('children', []):
            self._workflow_import_action(child, model, label, notes, {
                'usage': 'ir_actions_server', 'parent_id': action.id,
            })
        return action

    def _workflow_import_fields(self, model, values, names, label, notes):
        result = {}
        for name in names:
            field = model._fields.get(name)
            if not field or name not in values:
                continue
            value = values[name]
            if field.type in ('many2one', 'many2one_reference', 'reference'):
                target = self._workflow_import_ref(value, label, notes)
                if target and field.type == 'reference':
                    result[name] = f"{target._name},{target.id}"
                elif target:
                    result[name] = target.id
            elif field.type == 'many2many':
                targets = [self._workflow_import_ref(ref, label, notes) for ref in value]
                result[name] = [fields.Command.set([target.id for target in targets if target])]
            else:
                result[name] = value
        return result

    def _workflow_import_ref(self, ref, label, notes):
        """The record described by ``ref`` in this database, or None."""
        target = None
        if ref['model'] == 'ir.model':
            target = self.env['ir.model']._get(ref['name'])
        elif ref['model'] == 'ir.model.fields':
            if ref['of'] in self.env:
                target = self.env['ir.model.fields']._get(ref['of'], ref['name'])
        elif ref['model'] in self.env:
            Model = self.env[ref['model']]
            target = ref.get('xml_id') and self.env.ref(ref['xml_id'], raise_if_not_found=False)
            if not target or target._name != ref['model']:
                # Two records with the same name: let the user choose.
                found = Model.search([('display_name', '=', ref['name'])], limit=2)
                target = found if len(found) == 1 else None
        if not target:
            notes.append(self.env._(
                "%(workflow)s: \"%(name)s\" (%(model)s) was not found.",
                workflow=label, name=ref['name'], model=ref['model'],
            ))
            return None
        return target
