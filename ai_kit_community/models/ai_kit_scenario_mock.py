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


class AiKitScenarioMock(models.Model):
    _name = "ai.kit.scenario.mock"
    _description = "AI Kit Scripted Tool Result"
    _rec_name = "tool_id"

    scenario_id = fields.Many2one("ai.kit.scenario", required=True, ondelete="cascade", index=True)
    tool_id = fields.Many2one("ai.kit.tool", required=True, ondelete="cascade")
    result = fields.Text(
        required=True, help="What the tool answers in this test instead of really running, usually JSON.",
    )

    _scenario_tool_uniq = models.Constraint(
        "UNIQUE (scenario_id, tool_id)", "A tool can have one scripted result per scenario.",
    )
