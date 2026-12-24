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
from odoo.exceptions import ValidationError

from ..tools import adapters, chat_runner

MAX_FALLBACK_DEPTH = 3
PURPOSES = [
    ("chat", "Chat"),
    ("embedding", "Embeddings (knowledge search)"),
    ("transcription", "Speech to text"),
    ("speech", "Text to speech"),
    ("image", "Image generation"),
]
# Words in a model identifier that give its purpose away, checked in order.
PURPOSE_HINTS = (
    ("embedding", ("embed", "bge-", "e5-", "minilm")),
    ("transcription", ("whisper", "transcribe", "stt")),
    ("speech", ("tts", "speech")),
    ("image", ("dall-e", "gpt-image", "imagen", "image-generation", "stable-diffusion", "flux")),
)


def guess_purpose(code):
    code = (code or "").lower()
    return next((purpose for purpose, hints in PURPOSE_HINTS if any(hint in code for hint in hints)), "chat")


class AiKitModel(models.Model):
    _name = "ai.kit.model"
    _description = "AI Kit Model"
    _order = "sequence, id"

    name = fields.Char(required=True)
    code = fields.Char(
        string="Model Identifier", required=True,
        help="Exact identifier the provider expects, for example the name shown in its model list.",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    provider_id = fields.Many2one("ai.kit.provider", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="provider_id.company_id", store=True)
    currency_id = fields.Many2one(related="provider_id.currency_id")
    is_local = fields.Boolean(related="provider_id.is_local")
    purpose = fields.Selection(
        selection=PURPOSES, required=True, default="chat",
        help="What the model is used for. Only chat models are offered in the assistant.",
    )
    supports_vision = fields.Boolean(
        string="Reads Images",
        help="The model accepts pictures, which document reading needs for photos and scans.",
    )
    supports_pdf = fields.Boolean(
        string="Reads PDF Files",
        help="The model accepts PDF files as they are. Otherwise the text of the PDF is sent.",
    )
    dimensions = fields.Integer(
        string="Embedding Size",
        help="Number of values per embedding. Leave at 0 for the provider's default.",
    )
    voice = fields.Char(help="Voice name the provider should use for read-aloud.")
    call_price = fields.Float(
        string="Price / Call", digits=(16, 6),
        help="For models billed per request, such as image generation.",
    )
    supports_stream = fields.Boolean(
        string="Streaming", default=True,
        help="Answers appear progressively. Turn off for models or servers that cannot stream.",
    )
    supports_tools = fields.Boolean(
        string="Tools", default=True,
        help="The model can call tools to look up and change data. Turned off automatically "
             "when the model refuses a request that offers tools.",
    )
    context_window = fields.Integer(string="Context Window (tokens)")
    max_output_tokens = fields.Integer(
        string="Output Limit (tokens)",
        help="Leave at 0 to let the provider decide.",
    )
    set_temperature = fields.Boolean(
        string="Send Temperature",
        help="Some models reject sampling parameters. Leave off unless the model needs a specific value.",
    )
    temperature = fields.Float(default=0.7, digits=(3, 2))
    # Plain floats: token prices and costs are far below a currency's rounding unit.
    input_price = fields.Float(string="Input Price / 1M tokens", digits=(16, 4))
    output_price = fields.Float(string="Output Price / 1M tokens", digits=(16, 4))
    cached_price = fields.Float(
        string="Cached Input Price / 1M tokens", digits=(16, 4),
        help="Price of input tokens the provider served from its cache. Leave at 0 to use the input price.",
    )
    fallback_model_id = fields.Many2one(
        "ai.kit.model", string="Fallback Model", ondelete="set null",
        help="Used when this model cannot be reached or is rate limited.",
    )

    _provider_code_uniq = models.Constraint(
        "UNIQUE (provider_id, code)", "This model identifier already exists for the provider.",
    )
    _temperature_range = models.Constraint(
        "CHECK (temperature >= 0 AND temperature <= 2)", "Temperature must be between 0 and 2.",
    )

    @api.depends("name", "provider_id.name")
    def _compute_display_name(self):
        for model in self:
            if model.provider_id.name and model.name:
                model.display_name = f"{model.provider_id.name} / {model.name}"
            else:
                model.display_name = model.name

    @api.constrains("fallback_model_id")
    def _check_fallback_model_id(self):
        for model in self:
            seen = model
            current = model.fallback_model_id
            while current:
                if current in seen:
                    raise ValidationError(self.env._("Fallback models cannot form a loop."))
                seen |= current
                current = current.fallback_model_id

    def _fallback_chain(self):
        """Return this model followed by its usable fallbacks, in order."""
        self.ensure_one()
        chain = self
        current = self.fallback_model_id
        while current and current not in chain and len(chain) <= MAX_FALLBACK_DEPTH:
            if current.active and current.provider_id.active:
                chain |= current
            current = current.fallback_model_id
        return chain

    def _get_call_spec(self, user=None):
        """Describe how to call this model as plain values, usable outside a transaction."""
        self.ensure_one()
        provider = self.provider_id
        return chat_runner.CallSpec(
            kind=provider.kind,
            model_code=self.code,
            endpoint=provider._get_endpoint(user),
            options=adapters.ChatOptions(
                max_tokens=self.max_output_tokens or None,
                temperature=self.temperature if self.set_temperature else None,
                max_tokens_param=provider.max_tokens_param,
                stream_usage=provider.stream_usage,
            ),
            timeout=provider.timeout,
            max_retries=provider.max_retries,
            supports_stream=self.supports_stream,
            mock_reply=provider.mock_reply or "",
            model_id=self.id,
        )

    def _get_cost(self, input_tokens, output_tokens, cached_tokens, calls=0):
        self.ensure_one()
        return (
            input_tokens * self.input_price
            + cached_tokens * (self.cached_price or self.input_price)
            + output_tokens * self.output_price
        ) / 1_000_000 + calls * self.call_price
