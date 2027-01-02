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
import json

from odoo import fields, models
from odoo.exceptions import UserError


class WorkflowStudioImport(models.TransientModel):
    """Create workflows from a file exported by Workflow Studio."""
    _name = 'workflow.studio.import'
    _description = "Import Workflows"

    file = fields.Binary(string="File", attachment=False)
    filename = fields.Char()
    notes = fields.Text(string="To Complete", readonly=True)
    automation_ids = fields.Many2many(
        comodel_name='base.automation', string="Workflows", readonly=True,
        # Imported workflows are archived.
        context={'active_test': False},
    )

    def action_import(self):
        self.ensure_one()
        if not self.file:
            raise UserError(self.env._("Choose a file to import."))
        try:
            data = json.loads(self.file.content.decode())
        except ValueError as error:
            raise UserError(self.env._("This file is not a valid workflow export.")) from error
        try:
            workflows, notes = self.env['base.automation']._workflow_import_data(data)
        except (KeyError, TypeError, AttributeError) as error:
            raise UserError(self.env._("This workflow export is damaged: %(error)s", error=error)) from error
        self.write({'automation_ids': workflows.ids, 'notes': "\n".join(dict.fromkeys(notes))})
        if not self.notes:
            return self.action_open_workflows()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Import Workflows"),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(False, 'form')],
            'target': 'new',
        }

    def action_open_workflows(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'workflow_automation_studio.base_automation_action_workflow'
        )
        action['context'] = {'default_is_workflow': True, 'active_test': False}
        if len(self.automation_ids) == 1:
            action['views'] = [(self.env.ref('base_automation.view_base_automation_form').id, 'form')]
            action['res_id'] = self.automation_ids.id
        else:
            action['domain'] = [('id', 'in', self.automation_ids.ids)]
        return action
