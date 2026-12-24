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
import re

from odoo import api, fields, models
from odoo.tools import SQL

from ..tools import similarity
from ..tools.builtin_records import register_builtin

WORD_RE = re.compile(r"\w{3,}", re.UNICODE)
MAX_QUERY_WORDS = 24
CANDIDATES = 40
# Above this many passages the meaning search only looks at the best keyword matches.
MAX_SCAN = 20_000
PREFILTER = 2_000
DEFAULT_PASSAGES = 6
MAX_PASSAGE_CHARS = 1500


class AiKitCollection(models.Model):
    _name = "ai.kit.collection"
    _description = "AI Kit Knowledge Collection"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    key = fields.Char(readonly=True, copy=False, help="Set on the collections AI Kit ships.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(
        translate=True, help="What the collection covers. The assistant reads this to decide when to search it.",
    )
    company_id = fields.Many2one(
        "res.company", string="Company", help="Leave empty to share the collection with every company.",
    )
    group_ids = fields.Many2many(
        "res.groups", string="Available To",
        help="Only members of these groups may search the collection. Leave empty for every AI Kit user.",
    )
    embedding_model_id = fields.Many2one(
        "ai.kit.model", string="Embedding Model", ondelete="set null", domain=[("purpose", "=", "embedding")],
        help="Leave empty to use the company's embedding model. Without any, search uses keywords only.",
    )
    is_strict = fields.Boolean(
        string="Answer Only From Sources",
        help="The assistant must say so when the sources do not hold the answer, instead of using what it knows.",
    )
    source_ids = fields.One2many("ai.kit.source", "collection_id", string="Sources")
    source_count = fields.Integer(compute="_compute_counts")
    chunk_count = fields.Integer(string="Passages", compute="_compute_counts")
    search_mode = fields.Char(compute="_compute_search_mode")

    @api.depends("source_ids.chunk_count")
    def _compute_counts(self):
        for collection in self:
            collection.source_count = len(collection.source_ids)
            collection.chunk_count = sum(collection.source_ids.mapped("chunk_count"))

    @api.depends("embedding_model_id", "company_id")
    def _compute_search_mode(self):
        has_pgvector = self.env["ai.kit.chunk"]._has_pgvector()
        for collection in self:
            model = collection._embedding_model()
            if not model:
                collection.search_mode = self.env._("Keywords only (no embedding model)")
            elif has_pgvector:
                collection.search_mode = self.env._("Keywords and meaning (pgvector)")
            else:
                collection.search_mode = self.env._("Keywords and meaning (built-in comparison)")

    def _embedding_model(self):
        self.ensure_one()
        model = self.embedding_model_id or (self.company_id or self.env.company).ai_kit_embedding_model_id
        # sudo: whether the model is usable is a setting, not something the user needs rights on.
        model = model.sudo()
        return model if model.active and model.provider_id.active and model.purpose == "embedding" else model.browse()

    def write(self, vals):
        if "embedding_model_id" in vals:
            before = {collection: collection._embedding_model() for collection in self}
        result = super().write(vals)
        if "embedding_model_id" in vals:
            # Vectors of two models cannot be compared: passages must be embedded again.
            changed = self.filtered(lambda collection: collection._embedding_model() != before[collection])
            changed.source_ids._mark_pending(reset=True)
        return result

    def action_reindex(self):
        self.source_ids._mark_pending(reset=True)

    def action_open_sources(self):
        self.ensure_one()
        self.check_access("read")
        action = self.env["ir.actions.act_window"]._for_xml_id("ai_kit_community.ai_kit_source_action")
        action["domain"] = [("collection_id", "=", self.id)]
        action["context"] = {"default_collection_id": self.id}
        return action

    @api.model
    def get_for_panel(self):
        """Collections the current user may ground a conversation on."""
        return [
            {"id": collection.id, "name": collection.name, "is_strict": collection.is_strict}
            for collection in self.search([("source_ids.chunk_count", ">", 0)])
        ]

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def _keyword_ids(self, question, limit):
        words = list(dict.fromkeys(WORD_RE.findall(question.lower())))[:MAX_QUERY_WORDS]
        if not words:
            return []
        # Raw SQL: full-text ranking has no ORM equivalent. Every value is a query parameter;
        # the words only hold letters, digits and underscores.
        self.env.cr.execute(SQL(
            """
            SELECT chunk.id
              FROM ai_kit_chunk chunk, to_tsquery('simple', %s) query
             WHERE chunk.collection_id IN %s AND chunk.search_vector @@ query
          ORDER BY ts_rank(chunk.search_vector, query) DESC, chunk.id
             LIMIT %s
            """,
            " | ".join(words), tuple(self.ids), limit,
        ))
        return [row[0] for row in self.env.cr.fetchall()]

    def _vector_ids(self, question, keyword_ids):
        """Passages closest in meaning to the question, for each embedding model in use."""
        Chunk = self.env["ai.kit.chunk"]
        ranked = []
        models = {}
        for collection in self:
            model = collection._embedding_model()
            if model:
                models.setdefault(model, self.browse())
                models[model] |= collection
        for model, collections in models.items():
            query = self.env["ai.kit.media"]._embed([question], model)[0]
            ids = tuple(collections.ids)
            if Chunk._has_pgvector():
                # Raw SQL: the distance operator belongs to the pgvector extension.
                self.env.cr.execute(SQL(
                    """
                    SELECT id FROM ai_kit_chunk
                     WHERE collection_id IN %s AND embedding_model_id = %s AND embedding_vec IS NOT NULL
                  ORDER BY embedding_vec <=> %s::vector, id
                     LIMIT %s
                    """,
                    ids, model.id, Chunk._vector_literal(query), CANDIDATES,
                ))
                ranked.append([row[0] for row in self.env.cr.fetchall()])
                continue
            domain = SQL("collection_id IN %s AND embedding_model_id = %s AND embedding IS NOT NULL", ids, model.id)
            self.env.cr.execute(SQL("SELECT count(*) FROM ai_kit_chunk WHERE %s", domain))
            if self.env.cr.fetchone()[0] > MAX_SCAN:
                prefilter = self._keyword_ids(question, PREFILTER) if keyword_ids else []
                if not prefilter:
                    continue
                domain = SQL("%s AND id IN %s", domain, tuple(prefilter))
            # Raw SQL: reading thousands of vectors through the ORM would cache every one of them.
            self.env.cr.execute(SQL("SELECT id, embedding FROM ai_kit_chunk WHERE %s", domain))
            matches = similarity.top_matches(query, self.env.cr.fetchall(), CANDIDATES)
            ranked.append([chunk_id for chunk_id, _score in matches])
        return ranked

    def _readable_chunks(self, chunks):
        """Drop the passages that quote a record the current user may not read.

        ``chunks`` are superuser records; the check itself runs with the user's rights,
        so access rights, record rules and the active companies all apply.
        """
        engine = self.env["ai.kit.engine"]
        allowed = {}
        by_model = {}
        for chunk in chunks:
            if chunk.res_model:
                by_model.setdefault(chunk.res_model, set()).add(chunk.res_id)
        for model_name, res_ids in by_model.items():
            allowed[model_name] = set()
            if model_name not in self.env or engine._blocked_fields(model_name)[0]:
                continue
            Model = self.env[model_name]
            if Model.has_access("read"):
                allowed[model_name] = set(Model.search([("id", "in", list(res_ids))]).ids)
        return chunks.filtered(lambda chunk: not chunk.res_model or chunk.res_id in allowed[chunk.res_model])

    def _retrieve(self, question, limit=DEFAULT_PASSAGES):
        """Return the passages that best answer ``question`` among those the user may read.

        ``self`` holds the collections to search, read with the user's own rights.

        :returns: list of dictionaries with ``title``, ``content`` and where the passage comes from
        """
        question = (question or "").strip()
        collections = self.filtered("active")
        if not question or not collections:
            return []
        # sudo: passages are internal rows nobody reads directly; access is decided by the
        # collection (checked by the ORM for ``self``) and, per quoted record, by _readable_chunks.
        Chunk = self.env["ai.kit.chunk"].sudo()
        Chunk.flush_model()
        keyword_ids = collections._keyword_ids(question, CANDIDATES)
        rankings = [keyword_ids, *collections._vector_ids(question, keyword_ids)]
        # More candidates than needed: some may be dropped by the access check.
        ordered = similarity.fuse(rankings, limit * 4)
        chunks = self._readable_chunks(Chunk.browse(ordered).exists())
        passages = []
        for chunk in chunks.sorted(lambda chunk: ordered.index(chunk.id))[:limit]:
            source = chunk.source_id
            title = source.name
            if chunk.res_model:
                title = self.env[chunk.res_model].browse(chunk.res_id).display_name or title
            passages.append({
                "chunk_id": chunk.id,
                "title": title,
                "content": (chunk.content or "")[:MAX_PASSAGE_CHARS],
                "collection": source.collection_id.name,
                "res_model": chunk.res_model or False,
                "res_id": chunk.res_id or False,
                "attachment_id": source.attachment_id.id if source.kind == "file" else False,
                "url": source.url if source.kind == "url" else False,
            })
        return passages

    @api.model
    def _ensure_hr_collection(self):
        """Ship an empty collection for staff policies once the Employees app is there."""
        # sudo: shipping a default on behalf of whoever opens the feature first.
        # lang=None: the shipped wording is the English source the translations hang on.
        Collection = self.sudo().with_context(active_test=False, lang=None)
        if not Collection.search_count([("key", "=", "hr_policies")], limit=1):
            register_builtin(Collection.create({
                "key": "hr_policies",
                "name": "HR Policies",
                "description": "Leave, expenses, remote work and other staff policies. Add your policy documents here.",
            }), "collection")
