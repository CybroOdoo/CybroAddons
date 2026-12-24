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
import json
from urllib.parse import urlsplit

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..tools import adapters, chat_runner
from ..tools.provider_errors import ProviderError
from .ai_kit_model import guess_purpose

# preset -> (wire format, base URL, authentication header, runs locally, max-token parameter)
PRESETS = {
    "openai": (adapters.OPENAI_COMPATIBLE, "https://api.openai.com/v1", "bearer", False, "max_completion_tokens"),
    "anthropic": (adapters.ANTHROPIC, "https://api.anthropic.com", "x_api_key", False, "max_tokens"),
    "gemini": (adapters.GEMINI, "https://generativelanguage.googleapis.com", "x_goog_api_key", False, "max_tokens"),
    "azure": (
        adapters.OPENAI_COMPATIBLE, "https://YOUR-RESOURCE.openai.azure.com/openai/v1",
        "api_key_header", False, "max_completion_tokens",
    ),
    "mistral": (adapters.OPENAI_COMPATIBLE, "https://api.mistral.ai/v1", "bearer", False, "max_tokens"),
    "groq": (adapters.OPENAI_COMPATIBLE, "https://api.groq.com/openai/v1", "bearer", False, "max_tokens"),
    "xai": (adapters.OPENAI_COMPATIBLE, "https://api.x.ai/v1", "bearer", False, "max_tokens"),
    "deepseek": (adapters.OPENAI_COMPATIBLE, "https://api.deepseek.com/v1", "bearer", False, "max_tokens"),
    "openrouter": (adapters.OPENAI_COMPATIBLE, "https://openrouter.ai/api/v1", "bearer", False, "max_tokens"),
    "ollama": (adapters.OPENAI_COMPATIBLE, "http://localhost:11434/v1", "bearer", True, "max_tokens"),
    "lmstudio": (adapters.OPENAI_COMPATIBLE, "http://localhost:1234/v1", "bearer", True, "max_tokens"),
    "vllm": (adapters.OPENAI_COMPATIBLE, "http://localhost:8000/v1", "bearer", True, "max_tokens"),
    "custom": (adapters.OPENAI_COMPATIBLE, "", "bearer", False, "max_tokens"),
    "mock": (chat_runner.MOCK, "", "bearer", True, "max_tokens"),
}
# Above this many new models, a fetch activates only the newest chat models.
MAX_ACTIVE_FETCHED = 10
NEWEST_ACTIVE_FETCHED = 5
PRESET_FIELDS = ("kind", "base_url", "auth_style", "is_local", "max_tokens_param")


class AiKitProvider(models.Model):
    _name = "ai.kit.provider"
    _description = "AI Kit Provider"
    _order = "sequence, id"

    def _default_currency_id(self):
        return self.env.ref("base.USD", raise_if_not_found=False) or self.env.company.currency_id

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", string="Company",
        help="Leave empty to share this provider with every company.",
    )
    preset = fields.Selection(
        selection=[
            ("openai", "OpenAI"),
            ("anthropic", "Anthropic"),
            ("gemini", "Google Gemini"),
            ("azure", "Azure OpenAI"),
            ("mistral", "Mistral"),
            ("groq", "Groq"),
            ("xai", "xAI"),
            ("deepseek", "DeepSeek"),
            ("openrouter", "OpenRouter"),
            ("ollama", "Ollama (local)"),
            ("lmstudio", "LM Studio (local)"),
            ("vllm", "vLLM (local)"),
            ("custom", "Other OpenAI-compatible server"),
            ("mock", "Mock (testing, no network)"),
        ],
        string="Service", required=True, default="openai",
    )
    kind = fields.Selection(
        selection=[
            (adapters.OPENAI_COMPATIBLE, "OpenAI-compatible"),
            (adapters.ANTHROPIC, "Anthropic Messages"),
            (adapters.GEMINI, "Gemini"),
            (chat_runner.MOCK, "Mock"),
        ],
        string="Wire Format", required=True, default=adapters.OPENAI_COMPATIBLE,
    )
    base_url = fields.Char(string="Base URL")
    auth_style = fields.Selection(
        selection=[
            ("bearer", "Authorization: Bearer"),
            ("api_key_header", "api-key header"),
            ("x_api_key", "x-api-key header"),
            ("x_goog_api_key", "x-goog-api-key header"),
        ],
        string="Authentication", required=True, default="bearer",
    )
    api_key = fields.Char(
        string="API Key", groups="ai_kit_community.ai_kit_community_group_admin", copy=False,
    )
    has_api_key = fields.Boolean(compute="_compute_has_api_key", compute_sudo=True)
    allow_personal_keys = fields.Boolean(
        string="Allow Personal Keys",
        help="Users may register their own key for this provider. Their key is used instead of the shared one.",
    )
    extra_headers = fields.Text(
        string="Extra Headers", groups="ai_kit_community.ai_kit_community_group_admin",
        help='Optional JSON object of headers added to every request, for example {"HTTP-Referer": "https://example.com"}.',
    )
    is_local = fields.Boolean(
        string="Runs Locally",
        help="Data sent to this provider stays on infrastructure you control.",
    )
    max_tokens_param = fields.Selection(
        selection=[
            ("max_tokens", "max_tokens"),
            ("max_completion_tokens", "max_completion_tokens"),
        ],
        string="Output Limit Parameter", required=True, default="max_tokens",
    )
    stream_usage = fields.Boolean(
        string="Ask Usage While Streaming", default=True,
        help="Asks OpenAI-compatible servers to report token counts at the end of a stream. "
             "Turn off for servers that reject the option.",
    )
    timeout = fields.Integer(string="Timeout (s)", default=120)
    max_retries = fields.Integer(string="Retries", default=2)
    currency_id = fields.Many2one(
        "res.currency", string="Price Currency", required=True, default=_default_currency_id,
    )
    model_ids = fields.One2many("ai.kit.model", "provider_id", string="Models")
    model_count = fields.Integer(compute="_compute_model_count")
    state = fields.Selection(
        selection=[("untested", "Not Tested"), ("ok", "Connected"), ("error", "Failed")],
        default="untested", readonly=True, copy=False,
    )
    last_error = fields.Text(readonly=True, copy=False)
    mock_reply = fields.Text(
        string="Mock Answer",
        help="Answer returned by the mock provider. Leave empty for a generic answer.",
    )
    host = fields.Char(compute="_compute_host")

    _timeout_positive = models.Constraint("CHECK (timeout > 0)", "The timeout must be positive.")
    _max_retries_range = models.Constraint(
        "CHECK (max_retries >= 0 AND max_retries <= 5)", "Retries must be between 0 and 5.",
    )

    @api.depends("api_key")
    def _compute_has_api_key(self):
        for provider in self:
            provider.has_api_key = bool(provider.api_key)

    @api.depends("model_ids")
    def _compute_model_count(self):
        counts = dict(self.env["ai.kit.model"]._read_group(
            [("provider_id", "in", self.ids)], ["provider_id"], ["__count"],
        ))
        for provider in self:
            provider.model_count = counts.get(provider, 0)

    @api.depends("base_url", "kind")
    def _compute_host(self):
        for provider in self:
            provider.host = urlsplit(provider.base_url or "").netloc or False

    @api.onchange("preset")
    def _onchange_preset(self):
        if self.preset:
            self.update(self._preset_values(self.preset))
            if not self.name:
                self.name = dict(self._fields["preset"].selection)[self.preset]

    @api.constrains("extra_headers")
    def _check_extra_headers(self):
        # sudo: the constraint must read the admin-only field whoever triggers it.
        for provider in self.sudo():
            provider._parse_extra_headers()

    @api.constrains("base_url", "kind")
    def _check_base_url(self):
        for provider in self:
            if provider.kind == chat_runner.MOCK:
                continue
            parts = urlsplit(provider.base_url or "")
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise ValidationError(self.env._(
                    "Provider %s needs a base URL starting with http:// or https://.", provider.name,
                ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            preset = vals.get("preset")
            if preset in PRESETS:
                for name, value in self._preset_values(preset).items():
                    vals.setdefault(name, value)
        return super().create(vals_list)

    @api.model
    def _preset_values(self, preset):
        return dict(zip(PRESET_FIELDS, PRESETS[preset]))

    def _parse_extra_headers(self):
        self.ensure_one()
        if not self.extra_headers:
            return {}
        try:
            headers = json.loads(self.extra_headers)
        except ValueError as error:
            raise ValidationError(self.env._("Extra headers must be a JSON object.")) from error
        if not isinstance(headers, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in headers.items()
        ):
            raise ValidationError(self.env._("Extra headers must be a JSON object of text values."))
        return headers

    def _get_api_key(self, user=None):
        """Return the key to use for ``user``: their personal key, else the shared one."""
        self.ensure_one()
        # sudo: the key authenticates the outgoing call for users who may not read it;
        # it is only handed to the HTTP transport, never returned to a client.
        provider = self.sudo()
        if user and provider.allow_personal_keys:
            personal = self.env["ai.kit.user.key"].sudo().search(
                [("user_id", "=", user.id), ("provider_id", "=", provider.id)], limit=1,
            )
            if personal.api_key:
                return personal.api_key
        return provider.api_key or ""

    def _get_endpoint(self, user=None):
        self.ensure_one()
        return adapters.Endpoint(
            base_url=self.base_url or "",
            api_key=self._get_api_key(user),
            auth_style=self.auth_style,
            # sudo: extra headers are admin-only settings applied to every user's call.
            extra_headers=self.sudo()._parse_extra_headers(),
        )

    def _error_message(self, error):
        """Explain a :class:`ProviderError` in words a user can act on."""
        self.ensure_one()
        messages = {
            "auth": self.env._("%s rejected the API key. Check the key in the provider settings.", self.name),
            "rate_limit": self.env._("%s is rate limiting requests or the account is out of quota. Try again shortly.", self.name),
            "server": self.env._("%s is having trouble answering right now. Try again shortly.", self.name),
            "timeout": self.env._("%s took too long to answer.", self.name),
            "connection": self.env._("Could not reach %s. Check the base URL and the network.", self.name),
            "not_found": self.env._("%s does not know this model or address. Check the model identifier and base URL.", self.name),
            "bad_request": self.env._("%s refused the request.", self.name),
            "invalid_response": self.env._("%s returned an answer AI Kit could not read.", self.name),
            "unsupported": self.env._("%s cannot do this. Choose a model from another provider for this feature.", self.name),
        }
        message = messages.get(error.kind, messages["server"])
        if error.detail and self.env.user.has_group("ai_kit_community.ai_kit_community_group_manager"):
            message = self.env._("%(message)s\n\nDetails: %(detail)s", message=message, detail=error.detail)
        return message

    def action_fetch_models(self):
        """Create the models the provider advertises and that are not known yet."""
        self.ensure_one()
        # Checked first: the call below uses the shared key, which only administrators may spend this way.
        self.check_access("write")
        if self.kind == chat_runner.MOCK:
            infos = [adapters.ModelInfo(code="mock-model", name="Mock Model")]
        else:
            try:
                infos = chat_runner.list_models(self.kind, self._get_endpoint(), timeout=self.timeout)
            except ProviderError as error:
                self.write({"state": "error", "last_error": error.detail or error.kind})
                raise UserError(self._error_message(error)) from error
        known_codes = set(self.with_context(active_test=False).model_ids.mapped("code"))
        new_infos = [info for info in infos if (info.chat_capable or info.purpose) and info.code not in known_codes]
        # A long catalogue should not flood the model picker: only the newest chat models
        # start active, and none when the provider does not say how old its models are.
        is_long = len(new_infos) > MAX_ACTIVE_FETCHED
        newest = sorted(
            (info for info in new_infos if info.created and (info.purpose or guess_purpose(info.code)) == "chat"),
            key=lambda info: info.created, reverse=True,
        )[:NEWEST_ACTIVE_FETCHED]
        active_codes = {info.code for info in newest} if is_long else {info.code for info in new_infos}
        self.env["ai.kit.model"].create([
            {
                "provider_id": self.id,
                "code": info.code,
                "name": info.name or info.code,
                "purpose": info.purpose or guess_purpose(info.code),
                "context_window": info.context_window,
                "max_output_tokens": info.max_output_tokens,
                "input_price": info.input_price,
                "output_price": info.output_price,
                "active": info.code in active_codes,
            }
            for info in new_infos
        ])
        self.write({"state": "ok", "last_error": False})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self._fetched_message(len(new_infos), len(active_codes), is_long),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def _fetched_message(self, added, activated, is_long):
        if added == 1:
            return self.env._("1 new model was added.")
        if not is_long:
            return self.env._("%s new models were added.", added)
        if activated:
            return self.env._(
                "%(added)s new models were added and the %(activated)s newest chat models are active. "
                "Activate any others you want to offer.",
                added=added, activated=activated,
            )
        return self.env._("%s new models were added. Activate the ones you want to offer.", added)

    def action_test_connection(self):
        """Send a tiny chat request to the first model and report the outcome."""
        self.ensure_one()
        self.check_access("write")
        model = self.model_ids.filtered(lambda m: m.purpose == "chat")[:1]
        if not model:
            all_models = self.with_context(active_test=False).model_ids
            if not all_models:
                raise UserError(self.env._(
                    "Add or fetch at least one model before testing the connection."
                ))
            if all_models.filtered(lambda m: m.purpose == "chat"):
                raise UserError(self.env._(
                    "Unarchive at least one chat model before testing the connection."
                ))
            raise UserError(self.env._(
                "Add or activate a model with purpose 'Chat' before testing the connection."
            ))
        answer = self.env["ai.kit.engine"]._generate(
            "test", [{"role": "user", "content": "Reply with the single word: OK"}], model=model,
        )
        self.write({"state": "ok", "last_error": False})
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._(
                    "%(model)s answered: %(answer)s", model=model.name, answer=answer["text"][:120],
                ),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_open_models(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.act_window"]._for_xml_id("ai_kit_community.ai_kit_model_action")
        action["domain"] = [("provider_id", "=", self.id)]
        action["context"] = {
            "default_provider_id": self.id,
            "active_test": False,
            "search_default_filter_active": 1,
        }
        return action

    @api.model
    def get_data_flow(self):
        """Describe, for the data-flow page, where data is sent for each feature."""
        self.browse().check_access("read")
        company = self.env.company
        engine = self.env["ai.kit.engine"]
        feature_labels = dict(self.env["ai.kit.usage"]._fields["feature"]._description_selection(self.env))
        features = []
        for feature in ("chat", "writing", "extraction", "knowledge", "transcription", "speech", "image"):
            model = engine._select_model(feature, raise_if_none=False)
            features.append({
                "feature": feature,
                "label": feature_labels[feature],
                "model": model.display_name or False,
                "provider": model.provider_id.name or False,
                "host": model.provider_id.host or False,
                "is_local": model.provider_id.is_local,
            })
        providers = [
            {
                "id": provider.id,
                "name": provider.name,
                "service": dict(self._fields["preset"]._description_selection(self.env))[provider.preset],
                "host": provider.host or False,
                "is_local": provider.is_local,
                "models": provider.model_ids.mapped("name"),
                "personal_keys": provider.allow_personal_keys,
            }
            # A provider without a model, such as a ready-made one nobody set up, receives nothing.
            for provider in self.search([("model_ids", "!=", False)])
        ]
        return {
            "company": company.name,
            "disabled": engine._is_disabled(),
            "features": features,
            "providers": providers,
        }
