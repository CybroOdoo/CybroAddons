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
import time

from odoo import api, fields, models
from odoo.exceptions import LockError, UserError

from .ai_kit_tool import RISKS
from .ai_kit_toolbox import ToolError

ROLLED_BACK = "Not carried out: another step of the same plan failed, so the whole plan was rolled back."
EXPIRED = "Not carried out: the user moved on without approving this action."


class _PlanFailed(Exception):
    """Raised to roll back every step of a plan approved together."""


class AiKitToolCall(models.Model):
    _name = "ai.kit.tool.call"
    _description = "AI Kit Action"
    _order = "id desc"

    name = fields.Char(string="Action", required=True, readonly=True)
    message_id = fields.Many2one("ai.kit.message", required=True, ondelete="cascade", index=True, readonly=True)
    conversation_id = fields.Many2one(related="message_id.conversation_id", store=True, index=True)
    user_id = fields.Many2one(related="message_id.conversation_id.user_id", store=True, index=True)
    company_id = fields.Many2one(related="message_id.conversation_id.company_id", store=True)
    round = fields.Integer(readonly=True)
    sequence = fields.Integer(readonly=True)
    call_ref = fields.Char(string="Provider Reference", readonly=True)
    tool_key = fields.Char(string="Tool Key", readonly=True)
    tool_id = fields.Many2one("ai.kit.tool", ondelete="set null", readonly=True)
    risk = fields.Selection(selection=RISKS, readonly=True)
    arguments = fields.Json(readonly=True)
    provider_meta = fields.Json(readonly=True)
    lead_text = fields.Text(readonly=True)
    state = fields.Selection(
        selection=[
            ("pending", "Waiting for Approval"),
            ("done", "Done"),
            ("failed", "Failed"),
            ("rejected", "Rejected"),
            ("cancelled", "Not Carried Out"),
            ("undone", "Undone"),
        ],
        required=True, default="pending", readonly=True, index=True,
    )
    result = fields.Text(help="What the assistant was told about the outcome.", readonly=True)
    summary = fields.Char(readonly=True)
    preview = fields.Json(readonly=True)
    can_undo = fields.Boolean(readonly=True)
    undo_data = fields.Json(readonly=True)
    client_action = fields.Json(readonly=True)
    res_model = fields.Char(string="Document Model", readonly=True)
    res_ids = fields.Json(string="Documents", readonly=True)
    approver_id = fields.Many2one("res.users", ondelete="set null", readonly=True)
    decision_date = fields.Datetime(readonly=True)
    duration_ms = fields.Integer(string="Duration (ms)", readonly=True)
    auto_approved = fields.Boolean(
        readonly=True, help="The tool is configured to run without asking.",
    )

    # ------------------------------------------------------------------
    # Client payload
    # ------------------------------------------------------------------

    def _to_client(self):
        return [
            {
                "id": call.id,
                "key": call.tool_key,
                "title": call.name,
                "risk": call.risk,
                "state": call.state,
                "summary": call.summary or "",
                "preview": call.preview or {},
                "can_undo": call.can_undo,
                "client_action": call.client_action or False,
            }
            for call in self.sorted(lambda call: (call.round, call.sequence, call.id))
        ]

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def _run(self, toolbox, auto=False):
        """Run one call with ``toolbox`` (bound to the acting user) and store the outcome.

        ``self`` is a superuser record: users cannot write their own calls.
        """
        self.ensure_one()
        started = time.monotonic()
        ok, outcome = toolbox._execute(self.tool_key, self.arguments)
        vals = {
            "duration_ms": int((time.monotonic() - started) * 1000),
            "state": "done" if ok else "failed",
            "result": outcome["result"],
            "summary": outcome.get("summary") or False,
        }
        if ok:
            vals.update(
                undo_data=outcome.get("undo") or False,
                client_action=outcome.get("client_action") or False,
                res_model=outcome.get("res_model") or self.res_model,
                res_ids=outcome.get("res_ids") or self.res_ids,
                can_undo=bool(outcome.get("undo")),
            )
        if self.risk != "read":
            vals.update(decision_date=fields.Datetime.now(), auto_approved=auto)
            if not auto:
                vals["approver_id"] = toolbox.env.uid
        self.write(vals)
        toolbox.env["ai.kit.audit.entry"]._log("executed" if ok else "failed", self)
        return ok

    def _check_mine(self, states):
        if not self:
            raise UserError(self.env._("This action no longer exists."))
        if any(call.user_id != self.env.user for call in self):
            raise UserError(self.env._("Only the person who asked can decide on this action."))
        try:
            # A second click or browser tab must not carry the same action out twice.
            self.sudo().lock_for_update()  # sudo: locking needs write access users do not have
        except LockError:
            raise UserError(self.env._("This action is being handled already.")) from None
        self.invalidate_recordset(["state"])
        if any(call.state not in states for call in self):
            raise UserError(self.env._("This action was already handled. Reload the conversation."))

    def _apply_edits(self, edits):
        """Merge the values the user changed on the approval card into the arguments."""
        self.ensure_one()
        args = dict(self.arguments or {})
        editable = {
            (row["target"], row["key"]) for row in (self.preview or {}).get("rows", []) if row.get("editable")
        }
        for row in edits:
            if not isinstance(row, dict) or (row.get("target"), row.get("key")) not in editable:
                raise UserError(self.env._("This value cannot be changed here."))
            if row["target"] == "values":
                args["values"] = dict(args.get("values") or {}, **{row["key"]: row.get("value")})
            else:
                args[row["key"]] = row.get("value")
        return args

    def action_approve(self, edits=None):
        """Carry out the pending actions the current user approves.

        Several actions approved together form a plan: if one fails, none is kept.

        :param edits: ``{call_id: [{"target", "key", "value"}]}`` changed on the cards
        :returns: the client payloads of the calls
        """
        self._check_mine(("pending",))
        self.env["ai.kit.engine"]._check_allowed("chat")
        toolbox = self.env["ai.kit.toolbox"]
        # sudo: state bookkeeping only; the action itself runs through the toolbox as the user.
        calls = self.sudo().sorted(lambda call: (call.round, call.sequence, call.id))
        edits = edits or {}
        for call in calls:
            try:
                args = call._apply_edits(edits.get(str(call.id)) or edits.get(call.id) or [])
                prepared = toolbox._prepare(call.tool_key, args)
            except ToolError as error:
                raise UserError(self.env._("This action can no longer be carried out: %s", error)) from None
            call.write({
                "arguments": prepared["args"], "preview": prepared.get("preview") or {},
                "name": prepared["title"],
            })
        failed = self.browse()
        failure = {}
        try:
            with self.env.cr.savepoint():
                for call in calls:
                    if not call._run(toolbox):
                        failed = call
                        failure = {"result": call.result, "summary": call.summary}
                        raise _PlanFailed
        except _PlanFailed:
            # The savepoint also rolled back the bookkeeping: store the outcome again.
            calls.invalidate_recordset()
            for call in calls:
                if call == failed:
                    call.write({
                        "state": "failed",
                        "result": failure["result"],
                        "summary": failure["summary"] or self.env._("Failed; nothing was changed"),
                        "approver_id": self.env.uid,
                        "decision_date": fields.Datetime.now(),
                    })
                    self.env["ai.kit.audit.entry"]._log("failed", call)
                else:
                    call.write({
                        "state": "cancelled", "result": ROLLED_BACK,
                        "summary": self.env._("Rolled back with the rest of the plan"),
                    })
                    self.env["ai.kit.audit.entry"]._log("rolled_back", call)
        return calls._to_client()

    def action_approve_here(self):
        """Approve from the list of actions, for changes proposed outside the panel (MCP, runs)."""
        self.action_approve()
        return True

    def action_reject_here(self):
        self.action_reject()
        return True

    def action_reject(self, reason=None):
        self._check_mine(("pending",))
        reason = (reason or "").strip()[:500] if isinstance(reason, str) else ""
        # sudo: state bookkeeping only.
        calls = self.sudo()
        calls.write({
            "state": "rejected",
            "result": "The user rejected this action; do not try it again unless asked."
            + (f" Reason given: {reason}" if reason else ""),
            "summary": reason or self.env._("Rejected"),
            "approver_id": self.env.uid,
            "decision_date": fields.Datetime.now(),
        })
        for call in calls:
            self.env["ai.kit.audit.entry"]._log("rejected", call)
        return calls._to_client()

    def action_undo(self):
        self.ensure_one()
        self._check_mine(("done",))
        if not self.can_undo or not self.undo_data:
            raise UserError(self.env._("This action cannot be undone."))
        with self.env.cr.savepoint():
            self.env["ai.kit.toolbox"]._undo(self.undo_data)
        # sudo: state bookkeeping only.
        call = self.sudo()
        call.write({
            "state": "undone", "can_undo": False, "summary": self.env._("Undone"),
            "result": (call.result or "") + "\nThe user has since undone this action.",
        })
        self.env["ai.kit.audit.entry"]._log("undone", call)
        return call._to_client()

    def _expire(self):
        """Close pending calls the user left undecided."""
        pending = self.filtered(lambda call: call.state == "pending")
        pending.write({"state": "cancelled", "result": EXPIRED, "summary": self.env._("Not approved")})
        for call in pending:
            self.env["ai.kit.audit.entry"]._log("expired", call)

    def action_open_documents(self):
        self.ensure_one()
        self.check_access("read")
        if not self.res_model or self.res_model not in self.env or not self.res_ids:
            raise UserError(self.env._("This action is not linked to a document."))
        action = {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": self.res_model,
            "domain": [("id", "in", self.res_ids)],
            "views": [(False, "list"), (False, "form")],
        }
        if len(self.res_ids) == 1:
            action.update(views=[(False, "form")], res_id=self.res_ids[0])
        return action

    @api.model
    def get_pending_count(self):
        return self.search_count([("user_id", "=", self.env.uid), ("state", "=", "pending")])
