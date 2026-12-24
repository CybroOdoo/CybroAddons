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


class ResCompany(models.Model):
    _inherit = "res.company"

    ai_kit_chat_model_id = fields.Many2one(
        "ai.kit.model", string="Assistant Model", ondelete="set null", domain=[("purpose", "=", "chat")],
    )
    ai_kit_writing_model_id = fields.Many2one(
        "ai.kit.model", string="Writing Model", ondelete="set null", domain=[("purpose", "=", "chat")],
        help="Used by the editor commands. Falls back to the assistant model.",
    )
    ai_kit_extraction_model_id = fields.Many2one(
        "ai.kit.model", string="Document Reading Model", ondelete="set null",
        domain=[("purpose", "=", "chat")],
        help="Used to read documents. Pick a model that reads images. Falls back to the assistant model.",
    )
    ai_kit_embedding_model_id = fields.Many2one(
        "ai.kit.model", string="Embedding Model", ondelete="set null", domain=[("purpose", "=", "embedding")],
        help="Used for knowledge collections that do not name their own. Without one, knowledge search uses keywords only.",
    )
    ai_kit_transcription_model_id = fields.Many2one(
        "ai.kit.model", string="Speech-to-Text Model", ondelete="set null",
        domain=[("purpose", "=", "transcription")],
    )
    ai_kit_speech_model_id = fields.Many2one(
        "ai.kit.model", string="Read-Aloud Model", ondelete="set null", domain=[("purpose", "=", "speech")],
        help="Without one, answers are read aloud by the browser's own voice.",
    )
    ai_kit_image_model_id = fields.Many2one(
        "ai.kit.model", string="Image Model", ondelete="set null", domain=[("purpose", "=", "image")],
    )
    ai_kit_mark_generated = fields.Boolean(
        string="Mark AI-Written Messages", default=True,
        help="Add a line saying a note or message was written with AI when the assistant posts it.",
    )
    ai_kit_instructions = fields.Text(
        string="Organisation Instructions",
        help="Added to every request, for example your company's tone of voice or business context.",
    )
    ai_kit_tools_enabled = fields.Boolean(
        string="Assistant Tools", default=True,
        help="Let the assistant look up and change data with the user's own access rights.",
    )
    ai_kit_mask_pii = fields.Boolean(
        string="Mask Personal Data",
        help="Replace e-mail addresses, phone numbers, bank accounts and card numbers by "
             "placeholders before a request leaves, and put them back in the answer.",
    )
    ai_kit_mask_skip_local = fields.Boolean(
        string="No Masking For Local Models", default=True,
        help="Requests that can only reach local models are sent unmasked.",
    )
    ai_kit_mask_patterns = fields.Text(
        string="Extra Patterns To Mask",
        help="One regular expression per line, for identifiers specific to your organisation.",
    )
    ai_kit_trace_chats = fields.Boolean(
        string="Keep Traces Of Panel Conversations",
        help="Keep every model call of the assistant panel step by step, as sent to the provider. "
             "Runs of custom assistants outside the panel and test runs are always traced.",
    )
    ai_kit_retention_conversations = fields.Integer(
        string="Keep Conversations (days)",
        help="Conversations without activity for this long are deleted with their messages. 0 keeps them.",
    )
    ai_kit_retention_usage = fields.Integer(
        string="Keep Usage Log (days)", help="Usage rows older than this are deleted. 0 keeps them.",
    )
    ai_kit_retention_traces = fields.Integer(
        string="Keep Traces (days)", default=30, help="Trace steps older than this are deleted. 0 keeps them.",
    )
    ai_kit_retention_documents = fields.Integer(
        string="Keep Document Readings (days)",
        help="Finished document readings older than this are deleted with their file. 0 keeps them.",
    )
    ai_kit_retention_public = fields.Integer(
        string="Keep Public Chats (days)", default=90,
        help="Chats of website visitors and messaging contacts older than this are deleted. 0 keeps them.",
    )
