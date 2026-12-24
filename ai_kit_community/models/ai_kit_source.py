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
import ast
import hashlib
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import html2plaintext

from ..tools import web_fetch
from ..tools.chunking import clean_text, split_text
from ..tools.text_extract import UnsupportedFile, extract_text

from .ai_kit_toolbox import ToolError

_logger = logging.getLogger(__name__)

MAX_RECORDS = 5000
MAX_DOCUMENT_CHARS = 400_000
TEXT_FIELD_TYPES = ("char", "text", "html", "selection", "many2one", "date", "float", "integer", "monetary")
DEFAULT_FIELD_TYPES = ("char", "text", "html")


class AiKitSource(models.Model):
    _name = "ai.kit.source"
    _description = "AI Kit Knowledge Source"
    _order = "collection_id, sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    collection_id = fields.Many2one("ai.kit.collection", required=True, ondelete="cascade", index=True)
    kind = fields.Selection(
        selection=[
            ("file", "File"),
            ("url", "Web Page"),
            ("text", "Text"),
            ("records", "Records"),
        ],
        string="Type", required=True, default="file",
    )
    attachment_id = fields.Many2one("ir.attachment", string="Stored File", ondelete="set null", copy=False)
    file = fields.Binary(string="File", compute="_compute_file", inverse="_inverse_file")
    file_name = fields.Char()
    url = fields.Char(string="Address")
    text = fields.Text()
    model_id = fields.Many2one(
        "ir.model", string="Model", ondelete="cascade",
        domain=[("transient", "=", False), ("abstract", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", string="Model Name")
    field_ids = fields.Many2many(
        "ir.model.fields", string="Fields",
        domain="[('model_id', '=', model_id), ('ttype', 'in', ['char', 'text', 'html', 'selection', 'many2one', 'date', 'float', 'integer', 'monetary']), ('store', '=', True)]",
        help="Fields whose content is indexed. Leave empty for the name and every text field.",
    )
    domain = fields.Char(string="Filter", default="[]", help="Only records matching this filter are indexed.")
    auto_refresh = fields.Boolean(
        string="Keep Up To Date", default=True,
        help="New, changed and deleted records are picked up by the scheduled indexing.",
    )
    state = fields.Selection(
        selection=[("pending", "Waiting"), ("indexed", "Indexed"), ("failed", "Failed")],
        required=True, default="pending", readonly=True, copy=False,
    )
    error = fields.Text(readonly=True, copy=False)
    last_indexed = fields.Datetime(readonly=True, copy=False)
    chunk_ids = fields.One2many("ai.kit.chunk", "source_id", string="Passages")
    chunk_count = fields.Integer(string="Passages Count", compute="_compute_chunk_count", store=True)

    @api.depends("chunk_ids")
    def _compute_chunk_count(self):
        # sudo: a count of internal rows, shown to everyone who may read the source.
        counts = dict(self.env["ai.kit.chunk"].sudo()._read_group(
            [("source_id", "in", self.ids)], ["source_id"], ["__count"],
        ))
        for source in self:
            source.chunk_count = counts.get(source, 0)

    @api.depends("attachment_id.raw")
    def _compute_file(self):
        for source in self:
            source.file = source.attachment_id.raw if source.attachment_id else False

    def _inverse_file(self):
        self.attachment_id.unlink()
        for source in self:
            if source.file:
                source.attachment_id = self.env["ir.attachment"].create({
                    "name": source.file_name or source.name,
                    "raw": source.file.content,
                    "res_model": self._name,
                    "res_id": source.id,
                })
            source._mark_pending(reset=True)

    @api.constrains("kind", "url", "model_id", "domain", "attachment_id", "field_ids")
    def _check_definition(self):
        for source in self:
            if source.kind == "url" and not (source.url or "").startswith(("http://", "https://")):
                raise ValidationError(self.env._("The address of %s must start with http:// or https://.", source.name))
            if source.kind == "records":
                if not source.model_id or source.model_id.model not in self.env:
                    raise ValidationError(self.env._("Choose the model whose records %s indexes.", source.name))
                source._record_domain()
            attachment = source.attachment_id
            if attachment and (attachment.res_model != self._name or attachment.res_id != source.id):
                raise ValidationError(self.env._("The file of a source must be uploaded on that source."))

    @api.model_create_multi
    def create(self, vals_list):
        sources = super().create(vals_list)
        sources._check_readable()
        sources._trigger_indexing()
        return sources

    def write(self, vals):
        result = super().write(vals)
        if {"kind", "model_id", "field_ids"} & set(vals):
            self._check_readable()
        if {"kind", "url", "text", "model_id", "field_ids", "domain"} & set(vals):
            self._mark_pending(reset=True)
        return result

    def _check_readable(self):
        """Whoever defines a source must be allowed to read what it indexes, field by field.

        Indexing itself reads every record: a source must not become a way to read
        models or fields its author cannot open. Called from create and write, not
        from a constraint: constraints run as superuser and could not tell who asks.
        """
        for source in self.filtered(lambda source: source.kind == "records" and source.model_id):
            # sudo: only technical names are read; access is then checked for the current user.
            model_name = source.sudo().model_id.model
            try:
                Model = self.env["ai.kit.toolbox"]._model(model_name)
            except ToolError as error:
                raise ValidationError(self.env._(
                    "%(model)s cannot be indexed: %(reason)s", model=source.sudo().model_id.name, reason=error,
                )) from None
            for name in source.sudo().field_ids.mapped("name"):
                field = Model._fields.get(name)
                if not field or not Model.has_field_access(field, "read"):
                    raise ValidationError(self.env._("You are not allowed to index the field %s.", name))

    def _record_domain(self):
        self.ensure_one()
        try:
            domain = Domain(ast.literal_eval(self.domain or "[]"))
            domain.validate(self.env[self.model_id.model])
        except (ValueError, SyntaxError, TypeError, KeyError) as error:
            raise ValidationError(self.env._("The filter of %(source)s is not valid: %(error)s", source=self.name, error=error)) from error
        return domain

    def _mark_pending(self, reset=False):
        """Queue sources for indexing; ``reset`` forgets what was indexed so everything is redone."""
        if reset:
            # sudo: passages are internal rows managed through their source.
            self.env["ai.kit.chunk"].sudo().search([("source_id", "in", self.ids)]).unlink()
        self.write({"state": "pending", "error": False})
        self._trigger_indexing()

    def _trigger_indexing(self):
        if self:
            self.env.ref("ai_kit_community.ai_kit_knowledge_cron")._trigger()

    def action_index(self):
        self.check_access("write")
        for source in self:
            source._index()
        failed = self.filtered(lambda source: source.state == "failed")
        if not failed:
            return True
        # A notification, not an error: raising would roll back the reason stored on the source.
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "danger",
                "sticky": True,
                "message": failed[0].error if len(failed) == 1 else self.env._("%s sources could not be indexed.", len(failed)),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_reindex(self):
        self._mark_pending(reset=True)

    # ------------------------------------------------------------------
    # Content
    # ------------------------------------------------------------------

    def _record_text(self, record, field_names, blocked):
        lines = [record.display_name or ""]
        engine = self.env["ai.kit.engine"]
        for name in field_names:
            field = record._fields[name]
            # A field reserved to some groups would be quoted to everyone who may read the record.
            if name in blocked or name == record._rec_name or field.groups or engine._is_sensitive_field(field):
                continue
            value = record[name]
            if not value:
                continue
            if field.type == "html":
                value = html2plaintext(value).strip()
            elif field.type == "many2one":
                value = value.display_name
            elif field.type == "selection":
                value = dict(field._description_selection(self.env)).get(value, value)
            if value:
                lines.append(f"{field._description_string(self.env)}: {value}")
        return "\n".join(lines)

    def _documents(self):
        """Return ``[(res_model, res_id, text)]`` for everything this source covers."""
        self.ensure_one()
        if self.kind == "text":
            return [(False, 0, self.text or "")]
        if self.kind == "file":
            attachment = self.attachment_id
            if not attachment:
                raise UserError(self.env._("Upload a file first."))
            try:
                return [(False, 0, extract_text(attachment.raw.content, attachment.mimetype, attachment.name))]
            except UnsupportedFile as error:
                raise UserError(self.env._("%(name)s cannot be indexed: %(reason)s.", name=attachment.name, reason=error)) from None
        if self.kind == "url":
            # sudo: a system parameter only administrators set, for intranets that must be indexed.
            allow_private = self.env["ir.config_parameter"].sudo().get_bool("ai_kit_community.fetch_private_urls")
            try:
                content, mime, _final_url = web_fetch.fetch(self.url, allow_private=allow_private)
                return [(False, 0, extract_text(content, mime, self.url.split("?")[0]))]
            except (web_fetch.FetchError, UnsupportedFile) as error:
                raise UserError(self.env._("%(url)s cannot be indexed: %(reason)s", url=self.url, reason=error)) from None
        model_name = self.model_id.model
        if model_name not in self.env:
            raise UserError(self.env._("The model of this source is no longer installed."))
        # Data rules are applied as for a cloud provider: what is indexed may later be
        # quoted to any model, so fields kept local or never sent are left out.
        model_blocked, blocked = self.env["ai.kit.engine"]._blocked_fields(model_name)
        if model_blocked:
            raise UserError(self.env._("A data rule excludes %s from AI.", self.model_id.name))
        # sudo: the index covers every record; who may see a passage is decided when it is searched.
        Model = self.env[model_name].sudo().with_context(active_test=True, lang=self.env.user.lang)
        field_names = self.field_ids.mapped("name") or [
            name for name, field in Model._fields.items()
            if field.type in DEFAULT_FIELD_TYPES and field.store and not name.startswith("message_")
        ]
        records = Model.search(self._record_domain(), limit=MAX_RECORDS, order="id")
        return [(model_name, record.id, self._record_text(record, field_names, blocked)) for record in records]

    def _index(self):
        """Bring the passages of one source in line with its content.

        Documents whose text did not change keep their passages and embeddings, so a
        refresh only pays for what is new.
        """
        self.ensure_one()
        # sudo: passages are internal rows managed through their source.
        Chunk = self.env["ai.kit.chunk"].sudo()
        try:
            with self.env.cr.savepoint():
                documents = self._documents()
                model = self.collection_id._embedding_model()
                existing = {}
                for chunk in Chunk.search([("source_id", "=", self.id)]):
                    existing.setdefault((chunk.res_model or False, chunk.res_id or 0), Chunk.browse())
                    existing[chunk.res_model or False, chunk.res_id or 0] |= chunk
                vals_list = []
                for res_model, res_id, text in documents:
                    text = clean_text(text)[:MAX_DOCUMENT_CHARS]
                    fingerprint = hashlib.sha256(text.encode()).hexdigest()
                    current = existing.pop((res_model, res_id), Chunk.browse())
                    if current and current[0].document_hash == fingerprint and (
                        not model or all(chunk.embedding_model_id == model for chunk in current)
                    ):
                        continue
                    current.unlink()
                    vals_list.extend(
                        {
                            "source_id": self.id, "sequence": index, "content": passage,
                            "res_model": res_model, "res_id": res_id, "document_hash": fingerprint,
                        }
                        for index, passage in enumerate(split_text(text))
                    )
                # What is left belongs to documents that no longer exist.
                for stale in existing.values():
                    stale.unlink()
                chunks = Chunk.create(vals_list)
                if model and chunks:
                    vectors = self.env["ai.kit.media"]._embed(chunks.mapped("content"), model)
                    for chunk, vector in zip(chunks, vectors):
                        chunk._set_embedding(vector, model)
        except UserError as error:
            self.write({"state": "failed", "error": str(error)})
            return False
        self.write({"state": "indexed", "error": False, "last_indexed": fields.Datetime.now()})
        return True

    @api.model
    def _cron_index(self, refresh_hours=6):
        """Index waiting sources, then refresh record sources that are due."""
        cron = self.env["ir.cron"]
        due = fields.Datetime.subtract(fields.Datetime.now(), hours=refresh_hours)
        sources = self.search([
            "|", ("state", "=", "pending"),
            "&", "&", ("kind", "=", "records"), ("auto_refresh", "=", True),
            "&", ("state", "=", "indexed"), ("last_indexed", "<", due),
        ], order="state desc, last_indexed, id")
        remaining = len(sources)
        for source in sources:
            # Indexing spends the budget of the company the collection belongs to.
            company = source.collection_id.company_id or self.env.company
            source.with_company(company)._index()
            remaining -= 1
            if not cron._commit_progress(1, remaining=remaining):
                break
