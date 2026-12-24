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
from odoo.tools import SQL
from odoo.tools.binary import BinaryBytes

from ..tools import similarity


class AiKitChunk(models.Model):
    _name = "ai.kit.chunk"
    _description = "AI Kit Knowledge Passage"
    _order = "source_id, sequence, id"
    _rec_name = "content"

    source_id = fields.Many2one("ai.kit.source", required=True, ondelete="cascade", index=True, readonly=True)
    collection_id = fields.Many2one(related="source_id.collection_id", store=True, index=True)
    sequence = fields.Integer(readonly=True)
    content = fields.Text(readonly=True)
    res_model = fields.Char(string="Document Model", readonly=True)
    res_id = fields.Many2oneReference(string="Document", model_field="res_model", readonly=True)
    document_hash = fields.Char(readonly=True, help="Fingerprint of the text this passage was cut from.")
    embedding = fields.Binary(attachment=False, readonly=True)
    embedding_model_id = fields.Many2one("ai.kit.model", ondelete="set null", readonly=True)

    _document_idx = models.Index("(source_id, res_model, res_id)")

    def init(self):
        # Raw SQL: generated columns, GIN indexes and extension types cannot be declared as fields.
        self.env.cr.execute(SQL(
            """
            ALTER TABLE ai_kit_chunk ADD COLUMN IF NOT EXISTS search_vector tsvector
                GENERATED ALWAYS AS (to_tsvector('simple', coalesce(content, ''))) STORED
            """
        ))
        self.env.cr.execute(SQL(
            "CREATE INDEX IF NOT EXISTS ai_kit_chunk_search_vector_idx ON ai_kit_chunk USING GIN (search_vector)"
        ))
        if self._has_pgvector():
            self.env.cr.execute(SQL("ALTER TABLE ai_kit_chunk ADD COLUMN IF NOT EXISTS embedding_vec vector"))

    @api.model
    def _has_pgvector(self):
        """Whether the database has the pgvector extension and the column that uses it."""
        self.env.cr.execute(SQL(
            """
            SELECT 1 FROM pg_extension extension
              JOIN information_schema.columns col
                ON col.table_name = 'ai_kit_chunk' AND col.column_name = 'embedding_vec'
             WHERE extension.extname = 'vector'
            """
        ))
        return bool(self.env.cr.fetchone())

    @api.model
    def _vector_literal(self, vector):
        return "[" + ",".join(f"{value:.7g}" for value in vector) + "]"

    def _set_embedding(self, vector, model):
        """Store a normalised vector on one passage, in both representations when pgvector is there."""
        self.ensure_one()
        self.write({"embedding": BinaryBytes(similarity.pack(vector)), "embedding_model_id": model.id})
        if self._has_pgvector():
            self.flush_recordset()
            self.env.cr.execute(SQL(
                "UPDATE ai_kit_chunk SET embedding_vec = %s::vector WHERE id = %s",
                self._vector_literal(vector), self.id,
            ))
