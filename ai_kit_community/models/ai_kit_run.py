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


class AiKitRun(models.Model):
    _name = "ai.kit.run"
    _description = "AI Kit Assistant Run"
    _order = "id desc"
    _rec_name = "assistant_id"

    assistant_id = fields.Many2one("ai.kit.assistant", required=True, ondelete="cascade", index=True, readonly=True)
    user_id = fields.Many2one("res.users", string="Ran As", required=True, ondelete="cascade", index=True, readonly=True)
    company_id = fields.Many2one("res.company", required=True, ondelete="cascade", readonly=True)
    trigger = fields.Selection(
        selection=[
            ("schedule", "Schedule"),
            ("automation", "Automation Rule"),
            ("mention", "Mention"),
            ("channel", "Messaging Channel"),
            ("test", "Test Run"),
        ],
        required=True, readonly=True,
    )
    state = fields.Selection(
        selection=[
            ("running", "Running"),
            ("done", "Done"),
            ("waiting", "Waiting for Approval"),
            ("blocked", "Blocked"),
            ("failed", "Failed"),
        ],
        required=True, default="running", readonly=True,
    )
    stop_reason = fields.Selection(
        selection=[
            ("step_cap", "Step limit reached"),
            ("token_cap", "Token limit reached"),
            ("time_cap", "Time limit reached"),
            ("budget", "Budget used up or AI turned off"),
            ("approval", "A change needs approval"),
            ("error", "Error"),
        ],
        string="Stopped By", readonly=True,
    )
    prompt = fields.Text(string="Request", readonly=True)
    answer = fields.Text(readonly=True)
    conversation_id = fields.Many2one("ai.kit.conversation", ondelete="set null", readonly=True)
    message_id = fields.Many2one("ai.kit.message", ondelete="set null", readonly=True)
    res_model = fields.Char(string="Document Model", readonly=True)
    res_id = fields.Many2oneReference(string="Document", model_field="res_model", readonly=True)
    total_tokens = fields.Integer(string="Tokens", readonly=True)
    cost = fields.Float(digits=(16, 6), readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    duration_ms = fields.Integer(string="Duration (ms)", readonly=True)

    def action_open_trace(self):
        self.ensure_one()
        self.check_access("read")
        return self.message_id.action_open_trace()
