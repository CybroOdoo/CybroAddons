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


class WorkflowStudioRunLog(models.Model):
    """One line of the history of a workflow run."""
    _name = 'workflow.studio.run.log'
    _description = "Workflow Run Log"
    _order = 'id'

    run_id = fields.Many2one(
        comodel_name='workflow.studio.run',
        string="Run",
        required=True,
        index=True,
        ondelete='cascade',
    )
    step_id = fields.Many2one(
        comodel_name='workflow.studio.step',
        string="Step",
        ondelete='set null',
    )
    step_name = fields.Char(
        string="Step Name",
        help="Name of the step when it ran, kept if the step is deleted later.",
    )
    status = fields.Selection(
        selection=[
            ('done', "Done"),
            ('waiting', "Waiting"),
            ('failed', "Failed"),
            ('info', "Info"),
        ],
        string="Status",
        required=True,
    )
    message = fields.Text(string="Details")
    date = fields.Datetime(string="Date", default=fields.Datetime.now, required=True)
