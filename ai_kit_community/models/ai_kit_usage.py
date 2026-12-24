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


class AiKitUsage(models.Model):
    _name = "ai.kit.usage"
    _description = "AI Kit Usage"
    _order = "id desc"
    _rec_name = "model_code"

    user_id = fields.Many2one("res.users", string="User", ondelete="set null", index=True, readonly=True)
    company_id = fields.Many2one("res.company", string="Company", ondelete="cascade", index=True, readonly=True)
    feature = fields.Selection(
        selection=[
            ("chat", "Assistant"),
            ("writing", "Writing Tools"),
            ("search", "AI Search"),
            ("smart_field", "Smart Fields"),
            ("automation", "Automation"),
            ("knowledge", "Knowledge"),
            ("extraction", "Document Reading"),
            ("transcription", "Speech to Text"),
            ("speech", "Read Aloud"),
            ("image", "Images"),
            ("digest", "Digests"),
            ("bot", "Public Chat Bot"),
            ("hr", "HR Helpers"),
            ("test", "Connection Test"),
        ],
        required=True, readonly=True,
    )
    provider_id = fields.Many2one("ai.kit.provider", ondelete="set null", readonly=True)
    model_id = fields.Many2one("ai.kit.model", ondelete="set null", readonly=True)
    model_code = fields.Char(string="Model Identifier", readonly=True)
    is_local = fields.Boolean(string="Local", readonly=True)
    input_tokens = fields.Integer(readonly=True)
    output_tokens = fields.Integer(readonly=True)
    cached_tokens = fields.Integer(readonly=True)
    total_tokens = fields.Integer(readonly=True)
    estimated = fields.Boolean(
        string="Estimated", readonly=True,
        help="The provider did not report token counts, so they were estimated from the text length.",
    )
    # A float, not a monetary: a single request usually costs less than a cent.
    cost = fields.Float(digits=(16, 6), readonly=True, aggregator="sum")
    currency_id = fields.Many2one("res.currency", string="Cost Currency", readonly=True)
    duration_ms = fields.Integer(string="Duration (ms)", readonly=True)
    status = fields.Selection(
        selection=[("ok", "Completed"), ("stopped", "Stopped"), ("error", "Failed")],
        required=True, default="ok", readonly=True,
    )
    error_kind = fields.Char(readonly=True)
    error_message = fields.Text(readonly=True)
    conversation_id = fields.Many2one("ai.kit.conversation", ondelete="set null", readonly=True, index="btree_not_null")
    message_id = fields.Many2one("ai.kit.message", ondelete="set null", readonly=True, index="btree_not_null")
    assistant_id = fields.Many2one("ai.kit.assistant", ondelete="set null", readonly=True, index="btree_not_null")
    request_count = fields.Integer(string="Model Calls", default=1, readonly=True)
    res_model = fields.Char(string="Document Model", readonly=True)
    res_id = fields.Many2oneReference(string="Document", model_field="res_model", readonly=True)

    _budget_idx = models.Index("(company_id, create_date)")
