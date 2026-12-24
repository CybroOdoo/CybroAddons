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


class AiKitRequirementLine(models.Model):
    _name = "ai.kit.requirement.line"
    _description = "AI Kit Resume Check Line"
    _order = "check_id, sequence, id"
    _rec_name = "requirement"

    check_id = fields.Many2one("ai.kit.requirement.check", required=True, ondelete="cascade", index=True, readonly=True)
    sequence = fields.Integer(readonly=True)
    requirement = fields.Text(readonly=True)
    verdict = fields.Selection(
        selection=[("met", "Stated in the resume"), ("not_met", "Contradicted by the resume"), ("unclear", "Not stated")],
        string="Finding", required=True, readonly=True,
    )
    evidence = fields.Text(string="Passage Of The Resume", readonly=True)
