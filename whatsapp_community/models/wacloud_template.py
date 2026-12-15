# -*- coding: utf-8 -*-
import mimetypes
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools.cloud_api import WaCloudError

PLACEHOLDER_RE = re.compile(r"\{\{\s*(\d+)\s*\}\}")


class WaCloudTemplate(models.Model):
    _name = "wacloud.template"
    _description = "WhatsApp Template"
    _order = "name"

    name = fields.Char(required=True)
    template_name = fields.Char("Meta Name", required=True,
                                 help="snake_case name registered with Meta, e.g. order_ready")
    account_id = fields.Many2one("wacloud.account", required=True)
    company_id = fields.Many2one(related="account_id.company_id", store=True)
    lang_code = fields.Char("Language", default="en_US", required=True)
    category = fields.Selection([
        ("marketing", "Marketing"),
        ("utility", "Utility"),
        ("authentication", "Authentication"),
    ], default="utility", required=True)
    model_id = fields.Many2one("ir.model", string="Applies to Model", ondelete="cascade")
    model_name = fields.Char(related="model_id.model", store=True)
    report_id = fields.Many2one("ir.actions.report", string="Attach Report")

    header_type = fields.Selection([
        ("none", "None"), ("text", "Text"), ("image", "Image"),
        ("document", "Document"), ("video", "Video"),
    ], default="none")
    header_text = fields.Char()
    header_sample = fields.Binary(
        "Header Sample", attachment=True,
        help="Example image/PDF/video Meta reviews with the template. Required "
             "to submit a template with a media header.")
    header_sample_filename = fields.Char()
    body_text = fields.Text(required=True, help="Use {{1}}, {{2}}, ... for variables")
    footer_text = fields.Char()
    button_ids = fields.One2many("wacloud.template.button", "template_id")
    variable_ids = fields.One2many("wacloud.template.variable", "template_id")

    meta_status = fields.Selection([
        ("draft", "Draft"), ("pending", "Pending"),
        ("approved", "Approved"), ("rejected", "Rejected"),
    ], default="draft", readonly=True, copy=False)
    meta_template_id = fields.Char(readonly=True, copy=False)
    rejection_reason = fields.Char(readonly=True, copy=False)
    active = fields.Boolean(default=True)

    _uniq_account_meta_name_lang = models.Constraint(
        "unique(account_id, template_name, lang_code)",
        "A template with this Meta Name and language already exists for this account.",
    )

    def action_submit_to_meta(self):
        # updates the template: refuse read-only users before calling Meta
        self.check_access("write")
        for tpl in self:
            tpl._check_variable_examples()
            try:
                payload = tpl._build_meta_payload()
                res = tpl.account_id._get_client().create_template(tpl.account_id.waba_id, payload)
            except WaCloudError as exc:
                raise UserError(self.env._("Meta rejected the template: %s", exc)) from exc
            tpl.meta_template_id = res.get("id")
            tpl.meta_status = (res.get("status") or "pending").lower()

    def _upload_header_sample(self):
        """Upload header_sample through Meta's resumable upload API and return
        the handle used as the header example."""
        self.ensure_one()
        if not self.header_sample:
            raise UserError(self.env._(
                "Add a Header Sample file: Meta requires an example %s to review "
                "a template with a media header.", self.header_type))
        if not self.account_id.app_id:
            raise UserError(self.env._(
                "Set the Meta App ID on account %s to submit templates with a "
                "media header.", self.account_id.name))
        filename = self.header_sample_filename or f"sample_{self.header_type}"
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return self.account_id._get_client().upload_sample_media(
            self.account_id.app_id, bytes(self.header_sample), mime, filename)

    def _check_variable_examples(self):
        """Meta rejects a template with {{n}} placeholders in the header or
        body unless every placeholder has a matching example value — surface
        that here as a clear error instead of Meta's generic "Invalid
        parameter" after a round-trip to the API."""
        self.ensure_one()
        missing = []
        texts = [("body", self.body_text)]
        if self.header_type == "text":
            texts.append(("header", self.header_text))
        for component, text in texts:
            indexes = {int(m) for m in PLACEHOLDER_RE.findall(text or "")}
            have = {
                v.index for v in self.variable_ids
                if v.component == component and (v.demo_value or v.static_value)
            }
            for idx in sorted(indexes - have):
                missing.append(self.env._("%(component)s {{%(index)s}}",
                                          component=component.capitalize(), index=idx))
        if missing:
            raise UserError(self.env._(
                "Add a Demo Value for these placeholders in the Variables tab "
                "before submitting — Meta requires an example for every "
                "{{n}} in the template: %s",
                missing,
            ))

    def action_sync_status(self):
        # updates the template: refuse read-only users before calling Meta
        self.check_access("write")
        for tpl in self:
            try:
                res = tpl.account_id._get_client().get_templates(
                    tpl.account_id.waba_id, tpl.template_name)
            except WaCloudError as exc:
                raise UserError(self.env._("Could not reach Meta: %s", exc)) from exc
            # Meta's name filter is a partial match: pick the exact name+language
            data = next((
                d for d in res.get("data") or []
                if d.get("name") == tpl.template_name
                and d.get("language", tpl.lang_code) == tpl.lang_code
            ), None)
            if data:
                tpl.meta_template_id = data.get("id") or tpl.meta_template_id
                tpl.meta_status = (data.get("status") or "pending").lower()
                tpl.rejection_reason = data.get("rejected_reason")

    @api.model
    def _handle_status_update(self, account, value):
        tpl = self.browse()
        if value.get("message_template_id"):
            tpl = self.search([("account_id", "=", account.id),
                               ("meta_template_id", "=", str(value["message_template_id"]))], limit=1)
        if not tpl:
            domain = [("account_id", "=", account.id),
                      ("template_name", "=", value.get("message_template_name"))]
            if value.get("message_template_language"):
                domain.append(("lang_code", "=", value.get("message_template_language")))
            tpl = self.search(domain, limit=1)
        if tpl:
            event = (value.get("event") or "").lower()
            tpl.meta_status = event if event in ("approved", "rejected", "pending") else tpl.meta_status
            tpl.rejection_reason = value.get("reason")

    # -- payload assembly --------------------------------------------------
    def _build_meta_payload(self):
        """Assemble Meta's 'components' array from header/body/footer/buttons,
        with example values pulled from the demo_value of each variable."""
        self.ensure_one()
        components = []

        if self.header_type != "none":
            header = {"type": "HEADER", "format": self.header_type.upper()}
            if self.header_type == "text":
                header["text"] = self.header_text or ""
                examples = self._demo_values("header")
                if examples:
                    header["example"] = {"header_text": examples}
            else:
                header["example"] = {"header_handle": [self._upload_header_sample()]}
            components.append(header)

        body = {"type": "BODY", "text": self.body_text or ""}
        body_examples = self._demo_values("body")
        if body_examples:
            body["example"] = {"body_text": [body_examples]}
        components.append(body)

        if self.footer_text:
            components.append({"type": "FOOTER", "text": self.footer_text})

        if self.button_ids:
            buttons = []
            for btn in self.button_ids:
                b = {"type": btn.button_type.upper(), "text": btn.text}
                if btn.button_type == "url" and btn.url:
                    b["url"] = btn.url
                if btn.button_type == "phone_number" and btn.phone_number:
                    b["phone_number"] = btn.phone_number
                buttons.append(b)
            components.append({"type": "BUTTONS", "buttons": buttons})

        return {
            "name": self.template_name,
            "language": self.lang_code,
            "category": self.category.upper(),
            "components": components,
        }

    def _demo_values(self, component):
        self.ensure_one()
        vars_ = self.variable_ids.filtered(lambda v: v.component == component).sorted("index")
        return [v.demo_value or "" for v in vars_]

    # -- send-time rendering -------------------------------------------------
    def _render_components(self, record, header_media=None):
        """Resolve {{n}} from variable_ids (field paths or static values)
        against `record`. Returns the Cloud API 'components' array for
        send_template()."""
        self.ensure_one()
        components = []

        if header_media and header_media.get("type") in ("image", "document", "video"):
            mtype = header_media["type"]
            media_obj = {"id": header_media["id"]}
            if mtype == "document" and header_media.get("filename"):
                media_obj["filename"] = header_media["filename"]
            components.append({
                "type": "header",
                "parameters": [{"type": mtype, mtype: media_obj}],
            })
        else:
            header_params = self._render_params("header", record)
            if header_params:
                components.append({"type": "header", "parameters": header_params})

        body_params = self._render_params("body", record)
        if body_params:
            components.append({"type": "body", "parameters": body_params})

        for btn_idx, btn in enumerate(self.button_ids):
            if btn.button_type != "url":
                continue
            params = self.variable_ids.filtered(
                lambda v: v.component == "button" and v.index in (btn_idx + 1, btn.sequence)
            )
            if params:
                value = self._resolve_variable(params[0], record)
                components.append({
                    "type": "button", "sub_type": "url", "index": str(btn_idx),
                    "parameters": [{"type": "text", "text": value}],
                })

        return components

    def _render_body_text(self, record):
        """Body with each {{n}} replaced by its resolved value, as the
        customer receives it: stored on the outbound message and shown in
        the chat history instead of the raw placeholders."""
        self.ensure_one()
        values = {v.index: self._resolve_variable(v, record)
                  for v in self.variable_ids.filtered(lambda v: v.component == "body")}
        return re.sub(r"\{\{(\d+)\}\}",
                      lambda m: values.get(int(m.group(1)), m.group(0)),
                      self.body_text or "")

    def _render_params(self, component, record):
        self.ensure_one()
        vars_ = self.variable_ids.filtered(lambda v: v.component == component).sorted("index")
        return [{"type": "text", "text": self._resolve_variable(v, record)} for v in vars_]

    def _resolve_variable(self, variable, record):
        """Follow ``field_path`` through real fields only (never arbitrary
        attributes such as ``env`` or methods), falling back to static_value."""
        if variable.source == "static" or not record:
            return variable.static_value or ""
        value = record
        # "object.partner_id.name" (QWeb-style) and "partner_id.name" both work
        path = (variable.field_path or "").strip().removeprefix("object.")
        for part in path.split("."):
            if (not part or part.startswith("_")
                    or not isinstance(value, models.BaseModel) or part not in value._fields):
                value = ""
                break
            value = value[:1][part]
            if isinstance(value, models.BaseModel) and not value:
                value = ""
                break
        if isinstance(value, models.BaseModel):
            value = value.display_name
        # keep falsy-but-valid values such as 0 / 0.0; drop False / None
        result = "" if value is False or value is None else str(value)
        return result or (variable.static_value or "")

    def _render_report_attachment(self, record):
        """PDF of ``report_id`` for ``record``, as an ir.attachment. Rendered
        with the caller's access rights (``record``'s environment)."""
        self.ensure_one()
        pdf, _fmt = record.env["ir.actions.report"]._render_qweb_pdf(
            self.report_id.id, [record.id])
        name = re.sub(r"[^\w.-]", "_", record.display_name or "document")
        return record.env["ir.attachment"].create({
            "name": f"{name}.pdf", "raw": pdf, "mimetype": "application/pdf",
            "res_model": record._name, "res_id": record.id,
        })
