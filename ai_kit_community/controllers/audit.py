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
import csv
import io

from odoo import http
from odoo.http import request

COLUMNS = (
    "id", "logged_at", "event", "user_login", "approver_login", "auto_approved", "tool_key", "risk",
    "action_name", "res_model", "res_ids", "arguments", "summary", "redacted", "previous_hash", "entry_hash",
    "redaction_hash",
)
# Spreadsheet programs run a cell starting with one of these as a formula.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def _cell(value):
    text = "" if value in (None, False) else str(value)
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


class AiKitAuditController(http.Controller):

    @http.route("/ai_kit_community/audit/export", type="http", auth="user", methods=["GET"])
    def export(self, **kwargs):
        """Download the audit log, fingerprints included, so it can be checked outside Odoo."""
        Entry = request.env["ai.kit.audit.entry"]
        # Access rights decide who may export: the same people who may read the log.
        entries = Entry.search([], order="id")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(COLUMNS)
        for entry in entries:
            writer.writerow([_cell(entry[name]) if name != "id" else entry.id for name in COLUMNS])
        return request.make_response(buffer.getvalue(), headers=[
            ("Content-Type", "text/csv; charset=utf-8"),
            ("Content-Disposition", 'attachment; filename="ai_kit_audit_log.csv"'),
        ])
