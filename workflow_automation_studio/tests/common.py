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
from odoo.tests import TransactionCase

from odoo.addons.workflow_automation_studio.models.base_automation import SYNC_START_COUNTER


class WorkflowStudioCommon(TransactionCase):
    """Builds workflows on contacts, the model every Odoo database has."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Automation = cls.env['base.automation']
        cls.Step = cls.env['workflow.studio.step']
        cls.Run = cls.env['workflow.studio.run']
        cls.partner_model = cls.env.ref('base.model_res_partner')

    def setUp(self):
        super().setUp()
        # Tests never commit: reset the per-transaction count of started runs.
        self.env.cr.postcommit.data.pop(SYNC_START_COUNTER, None)

    @classmethod
    def _create_workflow(cls, name="Test workflow", trigger='on_create', **values):
        return cls.Automation.create({
            'name': name,
            'model_id': cls.partner_model.id,
            'trigger': trigger,
            'is_workflow': True,
            **values,
        })

    @classmethod
    def _create_action(cls, workflow, name, field='function', value='Done', model=None):
        """A server action writing ``value`` in ``field``."""
        return cls.env['ir.actions.server'].create({
            'name': name,
            'model_id': (model or cls.partner_model).id,
            'usage': 'workflow_studio',
            'workflow_automation_id': workflow.id,
            'state': 'object_write',
            'update_path': field,
            'evaluation_type': 'value',
            'value': value,
        })

    @classmethod
    def _add_step(cls, workflow, step_type, parent=None, branch=False, case=None, sequence=10, **values):
        return cls.Step.create({
            'automation_id': workflow.id,
            'step_type': step_type,
            'parent_id': parent.id if parent else False,
            'branch': branch,
            'case_id': case.id if case else False,
            'sequence': sequence,
            **values,
        })

    @classmethod
    def _add_write_step(cls, workflow, value, field='function', parent=None, branch=False, case=None,
                        sequence=10, model=None):
        action = cls._create_action(workflow, f"Set {field} to {value}", field=field, value=value, model=model)
        return cls._add_step(
            workflow, 'action', parent=parent, branch=branch, case=case, sequence=sequence, action_id=action.id,
        )

    def _runs(self, workflow, partners):
        return self.Run.search([('automation_id', '=', workflow.id), ('res_id', 'in', partners.ids)])
