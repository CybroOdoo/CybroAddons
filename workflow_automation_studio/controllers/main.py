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

from werkzeug.exceptions import BadRequest, NotFound

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition


class WorkflowStudioController(http.Controller):

    @http.route('/workflow_automation_studio/export', type='http', auth='user', methods=['GET'])
    def export_workflows(self, ids):
        """Download workflows as a JSON file."""
        # Exported actions can hold code and webhook URLs: builders only.
        if not request.env.user.has_group('workflow_automation_studio.group_workflow_studio_manager'):
            raise NotFound()
        try:
            workflow_ids = [int(workflow_id) for workflow_id in ids.split(',')]
        except ValueError as error:
            raise BadRequest() from error
        workflows = request.env['base.automation'].with_context(active_test=False).search([
            ('id', 'in', workflow_ids), ('is_workflow', '=', True),
        ])
        if not workflows:
            raise NotFound()
        content = json.dumps(workflows._workflow_export_data(), indent=2, ensure_ascii=False)
        filename = f"{workflows.name}.json" if len(workflows) == 1 else "workflows.json"
        return request.make_response(content, headers=[
            ('Content-Type', 'application/json; charset=utf-8'),
            ('Content-Disposition', content_disposition(filename)),
        ])
