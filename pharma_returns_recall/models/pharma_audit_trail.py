# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import models, tools
from odoo.tools import SQL
from odoo.tools.sql import table_exists


class PharmaAuditTrail(models.Model):
    """Extends the audit trail view to include delivery, returns, complaints and recalls."""
    _inherit = 'pharma.audit.trail'

    def init(self, _excluded_tables=None):
        """(Re)create the audit-trail SQL view including post-dispatch models."""
        excluded = set(_excluded_tables or ())
        candidate_tables = {
            'pharma.bmr': 'pharma_bmr',
            'pharma.qc.test.order': 'pharma_qc_test_order',
            'pharma.coa': 'pharma_coa',
            'stock.lot': 'stock_lot',
            'pharma.sop': 'pharma_sop',
            'pharma.deviation': 'pharma_deviation',
            'pharma.capa': 'pharma_capa',
            'pharma.delivery.confirmation': 'pharma_delivery_confirmation',
            'pharma.complaint': 'pharma_complaint',
            'pharma.recall': 'pharma_recall',
        }
        model_tables = {
            model: table
            for model, table in candidate_tables.items()
            if table not in excluded and table_exists(self.env.cr, table)
        }

        when_clauses = (
            SQL(' ').join(
                SQL(
                    "WHEN m.model = %s THEN (SELECT name FROM %s WHERE id = m.res_id)",
                    model,
                    SQL.identifier(table),
                )
                for model, table in model_tables.items()
            )
            if model_tables
            else SQL("WHEN FALSE THEN NULL")
        )
        model_in_list = (
            SQL(', ').join(SQL('%s', model) for model in model_tables)
            if model_tables
            else SQL('NULL')
        )

        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            SQL(
                """
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    v.id AS id,
                    m.date AS changed_on,
                    im.id AS model_id,
                    m.res_id AS res_id,
                    CASE
                    %s ELSE 'Unknown'
                    END AS record_name,
                    v.field_id AS field_id,
                    COALESCE(
                        v.old_value_char,
                        v.old_value_text,
                        CAST(v.old_value_integer AS VARCHAR),
                        CAST(v.old_value_float AS VARCHAR),
                        CAST(v.old_value_datetime AS VARCHAR)
                    ) AS old_value,
                    COALESCE(
                        v.new_value_char,
                        v.new_value_text,
                        CAST(v.new_value_integer AS VARCHAR),
                        CAST(v.new_value_float AS VARCHAR),
                        CAST(v.new_value_datetime AS VARCHAR)
                    ) AS new_value,
                    m.create_uid AS changed_by
                FROM mail_tracking_value v
                JOIN mail_message m ON v.mail_message_id = m.id
                LEFT JOIN ir_model im ON im.model = m.model
                WHERE m.model IN (%s)
            )
        """,
                SQL.identifier(self._table),
                when_clauses,
                model_in_list,
            )
        )

