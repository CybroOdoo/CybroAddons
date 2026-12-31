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
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestWorkflowStudioUi(HttpCase):

    def test_builder_tour(self):
        template = self.env.ref('workflow_automation_studio.workflow_template_follow_up')
        workflow = self.env['base.automation'].browse(template.action_workflow_use_template()['res_id'])
        workflow.workflow_call_only = True
        self.env['res.partner'].create({'name': "Tour contact"})
        self.start_tour(f"/odoo/workflows/{workflow.id}", 'workflow_studio_builder_tour', login='admin')

    def test_new_workflow_tour(self):
        self.start_tour("/odoo/workflows/new", 'workflow_studio_new_workflow_tour', login='admin')
        workflow = self.env['base.automation'].search([('name', '=', "Tour workflow")])
        self.assertTrue(workflow.is_workflow)
        self.assertEqual(workflow.action_server_ids.mapped('state'), ['workflow_studio'])
