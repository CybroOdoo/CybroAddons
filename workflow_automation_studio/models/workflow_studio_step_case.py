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
from odoo import api, fields, models


class WorkflowStudioStepCase(models.Model):
    """One case of a Switch step: records matching its filter follow it."""
    _name = 'workflow.studio.step.case'
    _description = "Workflow Switch Case"
    _order = 'sequence, id'

    step_id = fields.Many2one(
        comodel_name='workflow.studio.step',
        string="Switch",
        required=True,
        index=True,
        ondelete='cascade',
    )
    model_name = fields.Char(related='step_id.model_name')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Label", required=True)
    domain = fields.Char(string="Matches", default='[]', required=True)

    @api.constrains('domain', 'step_id')
    def _check_domain(self):
        for case in self:
            case.step_id._workflow_validate_domain(case.domain, case.model_name)
