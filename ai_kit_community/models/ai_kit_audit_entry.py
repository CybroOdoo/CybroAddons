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
import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# Arbitrary constant naming the advisory lock that serialises writers of the chain.
CHAIN_LOCK_KEY = 7_316_204_951
HASHED_FIELDS = (
    "logged_at", "event", "user_login", "approver_login", "auto_approved", "tool_key", "risk",
    "action_name", "res_model", "res_ids", "arguments", "summary", "call_ref", "conversation_ref",
)


class AiKitAuditEntry(models.Model):
    _name = "ai.kit.audit.entry"
    _description = "AI Kit Audit Entry"
    _order = "id desc"
    _rec_name = "action_name"

    logged_at = fields.Char(string="Logged At (UTC)", readonly=True)
    event = fields.Selection(
        selection=[
            ("proposed", "Proposed"),
            ("executed", "Carried Out"),
            ("failed", "Failed"),
            ("rejected", "Rejected"),
            ("rolled_back", "Rolled Back"),
            ("expired", "Not Approved"),
            ("undone", "Undone"),
            ("erased", "Personal Data Erased"),
        ],
        required=True, readonly=True,
    )
    user_id = fields.Many2one("res.users", string="User", ondelete="set null", readonly=True, index=True)
    user_login = fields.Char(readonly=True)
    approver_login = fields.Char(string="Approved By", readonly=True)
    auto_approved = fields.Boolean(string="Ran Without Asking", readonly=True)
    company_id = fields.Many2one("res.company", ondelete="set null", readonly=True)
    tool_key = fields.Char(string="Tool", readonly=True)
    risk = fields.Char(readonly=True)
    action_name = fields.Char(string="Action", readonly=True)
    res_model = fields.Char(string="Document Model", readonly=True)
    res_ids = fields.Char(string="Documents", readonly=True)
    arguments = fields.Text(readonly=True)
    summary = fields.Char(string="Result", readonly=True)
    call_ref = fields.Integer(string="Action Reference", readonly=True)
    conversation_ref = fields.Integer(string="Conversation Reference", readonly=True)
    previous_hash = fields.Char(readonly=True)
    entry_hash = fields.Char(string="Fingerprint", readonly=True, index=True)
    redacted = fields.Boolean(
        readonly=True,
        help="Personal data was erased from this entry on request. Its fingerprint still seals "
             "the entries around it, but no longer matches its own content.",
    )
    redaction_hash = fields.Char(
        string="Fingerprint After Erasure", readonly=True,
        help="Seals what is left of an entry after an erasure, so a later change to it is still detected.",
    )

    def _fingerprint(self, vals, previous_hash):
        payload = json.dumps([vals.get(name) or "" for name in HASHED_FIELDS], ensure_ascii=False, default=str)
        return hashlib.sha256(f"{previous_hash}|{payload}".encode()).hexdigest()

    @api.model
    def _log(self, event, call):
        """Append an entry about a tool call; each entry seals the one before it."""
        # sudo: the call is a bookkeeping row its own user cannot always read in full.
        call = call.sudo()
        vals = {
            "logged_at": fields.Datetime.to_string(fields.Datetime.now()),
            "event": event,
            "user_id": call.user_id.id,
            "user_login": call.user_id.login,
            "approver_login": call.approver_id.login or False,
            "auto_approved": call.auto_approved,
            "company_id": call.company_id.id,
            "tool_key": call.tool_key,
            "risk": call.risk,
            "action_name": call.name,
            "res_model": call.res_model or False,
            "res_ids": json.dumps(call.res_ids or []),
            "arguments": json.dumps(call.arguments or {}, ensure_ascii=False, sort_keys=True, default=str),
            "summary": call.summary or False,
            "call_ref": call.id,
            "conversation_ref": call.conversation_id.id,
        }
        return self._append(vals)

    @api.model
    def _log_event(self, event, action_name, summary):
        """Append an entry that is not about a tool call, such as an erasure."""
        return self._append({
            "logged_at": fields.Datetime.to_string(fields.Datetime.now()),
            "event": event,
            "user_id": self.env.uid,
            "user_login": self.env.user.login,
            "company_id": self.env.company.id,
            "action_name": action_name,
            "summary": summary,
        })

    @api.model
    def _append(self, vals):
        # The lock makes concurrent writers queue up, so the chain never forks. It is released at commit.
        self.env.cr.execute(SQL("SELECT pg_advisory_xact_lock(%s)", CHAIN_LOCK_KEY))
        # sudo: the log is written for every user and readable by managers only.
        previous = self.sudo().search([], order="id desc", limit=1)
        vals["previous_hash"] = previous.entry_hash or ""
        vals["entry_hash"] = self._fingerprint(vals, vals["previous_hash"])
        return super(AiKitAuditEntry, self.sudo()).create([vals])

    def _redact(self, vals):
        """Overwrite personal data in entries. Only the erasure feature calls this."""
        # sudo: entries are immutable for everyone; an erasure is the one sanctioned change.
        entries = self.sudo()
        super(AiKitAuditEntry, entries).write(dict(vals, redacted=True))
        for entry in entries:
            super(AiKitAuditEntry, entry).write({"redaction_hash": entry._redaction_fingerprint()})
        return True

    def _redaction_fingerprint(self):
        """Fingerprint of an erased entry: its original fingerprint sealed with what is left of it."""
        self.ensure_one()
        return self._fingerprint({name: self[name] for name in HASHED_FIELDS}, self.entry_hash)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(self.env._("Audit entries are written by AI Kit only."))

    def write(self, vals):
        raise UserError(self.env._("Audit entries cannot be changed."))

    def unlink(self):
        raise UserError(self.env._("Audit entries cannot be deleted."))

    @api.model
    def _find_break(self):
        """Return the first entry whose fingerprint does not match, or an empty recordset."""
        previous_hash = ""
        for entry in self.sudo().search([], order="id"):
            vals = {name: entry[name] for name in HASHED_FIELDS}
            # An entry erased on request keeps its place in the chain; what is left of it has its own seal.
            if entry.redacted:
                expected, found = entry._redaction_fingerprint(), entry.redaction_hash
            else:
                expected, found = self._fingerprint(vals, previous_hash), entry.entry_hash
            if entry.previous_hash != previous_hash or expected != found:
                return entry
            previous_hash = entry.entry_hash
        return self.browse()

    @api.model
    def action_verify(self):
        self.browse().check_access("read")
        broken = self._find_break()
        if broken:
            message = self.env._(
                "The log was altered: the entry of %(date)s (\"%(action)s\") or one before it was changed or removed.",
                date=broken.logged_at, action=broken.action_name,
            )
        else:
            message = self.env._("The audit log is intact: no entry was changed or removed.")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"type": "danger" if broken else "success", "message": message, "sticky": bool(broken)},
        }
