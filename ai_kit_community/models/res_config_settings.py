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


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ai_kit_disabled = fields.Boolean(
        string="Turn Off AI Kit", config_parameter="ai_kit_community.disabled",
        help="Kill switch: blocks every AI request for everyone, immediately.",
    )
    ai_kit_chat_model_id = fields.Many2one(related="company_id.ai_kit_chat_model_id", readonly=False)
    ai_kit_writing_model_id = fields.Many2one(related="company_id.ai_kit_writing_model_id", readonly=False)
    ai_kit_instructions = fields.Text(related="company_id.ai_kit_instructions", readonly=False)
    ai_kit_extraction_model_id = fields.Many2one(related="company_id.ai_kit_extraction_model_id", readonly=False)
    ai_kit_embedding_model_id = fields.Many2one(related="company_id.ai_kit_embedding_model_id", readonly=False)
    ai_kit_transcription_model_id = fields.Many2one(related="company_id.ai_kit_transcription_model_id", readonly=False)
    ai_kit_speech_model_id = fields.Many2one(related="company_id.ai_kit_speech_model_id", readonly=False)
    ai_kit_image_model_id = fields.Many2one(related="company_id.ai_kit_image_model_id", readonly=False)
    ai_kit_mark_generated = fields.Boolean(related="company_id.ai_kit_mark_generated", readonly=False)
    ai_kit_trace_chats = fields.Boolean(related="company_id.ai_kit_trace_chats", readonly=False)
    ai_kit_retention_conversations = fields.Integer(related="company_id.ai_kit_retention_conversations", readonly=False)
    ai_kit_retention_usage = fields.Integer(related="company_id.ai_kit_retention_usage", readonly=False)
    ai_kit_retention_traces = fields.Integer(related="company_id.ai_kit_retention_traces", readonly=False)
    ai_kit_retention_documents = fields.Integer(related="company_id.ai_kit_retention_documents", readonly=False)
    ai_kit_retention_public = fields.Integer(related="company_id.ai_kit_retention_public", readonly=False)
    ai_kit_history_limit = fields.Integer(
        string="Messages Sent As History", config_parameter="ai_kit_community.history_limit", default=20,
        help="How many previous messages of a conversation are sent with each new question.",
    )
    ai_kit_tools_enabled = fields.Boolean(related="company_id.ai_kit_tools_enabled", readonly=False)
    ai_kit_mask_pii = fields.Boolean(related="company_id.ai_kit_mask_pii", readonly=False)
    ai_kit_mask_skip_local = fields.Boolean(related="company_id.ai_kit_mask_skip_local", readonly=False)
    ai_kit_mask_patterns = fields.Text(related="company_id.ai_kit_mask_patterns", readonly=False)
    ai_kit_max_steps = fields.Integer(
        string="Steps Per Answer", config_parameter="ai_kit_community.max_steps", default=8,
        help="How many rounds of tool use the assistant may take to answer one question.",
    )
    ai_kit_max_turn_tokens = fields.Integer(
        string="Tokens Per Answer", config_parameter="ai_kit_community.max_turn_tokens", default=0,
        help="The assistant stops using tools once an answer has used this many tokens. 0 for no limit.",
    )
