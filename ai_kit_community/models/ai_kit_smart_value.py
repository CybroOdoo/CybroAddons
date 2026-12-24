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


class AiKitSmartValue(models.Model):
    _name = "ai.kit.smart.value"
    _description = "AI Kit Smart Field Value"
    _rec_name = "smart_field_id"

    smart_field_id = fields.Many2one("ai.kit.smart.field", required=True, ondelete="cascade", index=True)
    res_id = fields.Many2oneReference(string="Record", model_field="res_model", required=True, index=True)
    res_model = fields.Char(related="smart_field_id.model_name", store=True)
    state = fields.Selection(
        selection=[
            ("empty", "Not Filled"),
            ("filled", "Filled by AI"),
            ("stale", "Out of Date"),
            ("failed", "Failed"),
        ],
        required=True, default="empty",
    )
    is_locked = fields.Boolean(string="Locked")
    error = fields.Char()
    generated_on = fields.Datetime()
    generated_by_id = fields.Many2one("res.users", ondelete="set null")

    _record_uniq = models.Constraint("UNIQUE (smart_field_id, res_id)", "One state per record and smart field.")
