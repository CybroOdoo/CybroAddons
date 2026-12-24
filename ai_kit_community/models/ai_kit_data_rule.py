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


class AiKitDataRule(models.Model):
    _name = "ai.kit.data.rule"
    _description = "AI Kit Data Rule"
    _order = "model_name, id"

    name = fields.Char(compute="_compute_name")
    active = fields.Boolean(default=True)
    model_id = fields.Many2one(
        "ir.model", string="Model", required=True, ondelete="cascade", index=True,
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(string="Model Name", related="model_id.model", store=True, index=True)
    field_ids = fields.Many2many(
        "ir.model.fields", string="Fields", domain="[('model_id', '=', model_id)]",
        help="Leave empty to cover every record of the model.",
    )
    mode = fields.Selection(
        selection=[
            ("never", "Never send to any AI model"),
            ("local_only", "Send to local models only"),
        ],
        string="Rule", required=True, default="never",
    )
    note = fields.Char(string="Reason")

    @api.depends("model_id", "field_ids", "mode")
    def _compute_name(self):
        for rule in self:
            scope = ", ".join(rule.field_ids.mapped("field_description")) or self.env._("all data")
            rule.name = f"{rule.model_id.name}: {scope}" if rule.model_id else False

    @api.onchange("model_id")
    def _onchange_model_id(self):
        self.field_ids = False
