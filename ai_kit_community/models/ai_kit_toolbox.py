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
import logging
import re

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import html2plaintext, plaintext2html

_logger = logging.getLogger(__name__)

MAX_SEARCH_LIMIT = 50
DEFAULT_SEARCH_LIMIT = 10
MAX_WRITE_RECORDS = 50
MAX_RESULT_LENGTH = 12_000
MAX_TEXT_LENGTH = 800
MAX_DESCRIBED_FIELDS = 120
MAX_DESCRIBED_OPTIONS = 15
MAX_DESCRIPTION_LENGTH = 10_000
MAX_FILE_PART = 9000
VIEW_TYPES = ("list", "kanban", "form", "pivot", "graph")
ORDER_RE = re.compile(r"^[a-z0-9_]+( (asc|desc))?(, ?[a-z0-9_]+( (asc|desc))?)*$", re.IGNORECASE)
SPEC_RE = re.compile(r"^([a-z0-9_]+)(?::([a-z_]+))?$")
AGGREGATORS = ("sum", "avg", "min", "max", "count", "count_distinct")
GRANULARITIES = ("day", "week", "month", "quarter", "year")
# Models the assistant never reads, whatever the user's rights: secrets and settings.
MAX_HANDOFF_DEPTH = 2
TEST_RUN_RESULT = "Test run: this change was recorded as proposed and was not carried out."
UNREADABLE_PREFIXES = ("ai.kit.",)
UNREADABLE_MODELS = frozenset({"ir.config_parameter", "res.users.apikeys", "ir.logging"})
# Models the assistant never changes: the system itself, access rights and messaging internals.
UNWRITABLE_PREFIXES = ("ir.", "ai.kit.", "base.", "res.groups", "res.users", "res.company", "mail.", "bus.")
WRITABLE_TYPES = (
    "char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime",
    "selection", "many2one", "many2many",
)
EDITABLE_TYPES = ("char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime", "selection")
PREFERRED_FIELDS = (
    "email", "phone", "state", "stage_id", "user_id", "partner_id", "company_id", "date",
    "date_deadline", "amount_total", "expected_revenue", "create_date",
)

_MODEL = {"type": "string", "description": "Technical model name, for example res.partner."}
_DOMAIN = {
    "type": "array",
    "items": {},
    "description": (
        "Odoo search domain as a JSON list of conditions, for example "
        '[["is_company", "=", true], ["city", "ilike", "paris"]]. Use "|" and "&" as prefix '
        "operators. Empty list for all records."
    ),
}
_IDS = {"type": "array", "items": {"type": "integer"}, "description": "Record ids."}
_VALUES = {
    "type": "object",
    "description": (
        "Field values keyed by technical field name. Use ids (or exact names) for many2one "
        "fields, a list of ids for many2many fields, YYYY-MM-DD for dates and the technical "
        "key for selection fields."
    ),
}

TOOL_DEFS = {
    "find_models": {
        "risk": "read",
        "description": "Find the technical name of the business documents matching a word (for example 'contact', 'invoice', 'lead').",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Word to look for in model names."}},
            "required": ["query"],
        },
    },
    "describe_model": {
        "risk": "read",
        "description": "List the fields of a model (name, label, type, options) and the server actions the assistant may run on it. Call this before searching or writing on a model you have not used yet.",
        "parameters": {"type": "object", "properties": {"model": _MODEL}, "required": ["model"]},
    },
    "search_records": {
        "risk": "read",
        "description": "Search records the user can see and return chosen fields. Returns the total number of matches.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "domain": _DOMAIN,
                "fields": {"type": "array", "items": {"type": "string"}, "description": "Technical field names to return."},
                "order": {"type": "string", "description": "For example 'create_date desc'."},
                "limit": {"type": "integer", "description": f"Maximum {MAX_SEARCH_LIMIT}, default {DEFAULT_SEARCH_LIMIT}."},
                "offset": {"type": "integer"},
            },
            "required": ["model"],
        },
    },
    "read_record": {
        "risk": "read",
        "description": "Read one record in detail.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "id": {"type": "integer"},
                "fields": {"type": "array", "items": {"type": "string"}, "description": "Leave empty for the main fields."},
            },
            "required": ["model", "id"],
        },
    },
    "aggregate_records": {
        "risk": "read",
        "description": "Count records or compute totals, optionally grouped. Use this for every figure you report; never compute figures yourself from a list of records.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "domain": _DOMAIN,
                "group_by": {
                    "type": "array", "items": {"type": "string"},
                    "description": "Fields to group by. Date fields take a granularity: 'create_date:month'.",
                },
                "measures": {
                    "type": "array", "items": {"type": "string"},
                    "description": "'__count' or 'field:sum', 'field:avg', 'field:min', 'field:max'. Default ['__count'].",
                },
                "order": {"type": "string", "description": "For example 'amount_total:sum desc'."},
                "limit": {"type": "integer"},
            },
            "required": ["model"],
        },
    },
    "open_view": {
        "risk": "read",
        "description": "Open a list, kanban, form, pivot or graph view on the user's screen. For analysis questions, open a pivot or graph with the groupings and measures you used.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "view_type": {"type": "string", "enum": list(VIEW_TYPES)},
                "title": {"type": "string"},
                "domain": _DOMAIN,
                "record_id": {"type": "integer", "description": "Record to open (form view)."},
                "group_by": {"type": "array", "items": {"type": "string"}, "description": "Row groupings."},
                "column_group_by": {"type": "array", "items": {"type": "string"}, "description": "Column groupings (pivot only)."},
                "measures": {"type": "array", "items": {"type": "string"}, "description": "Technical names of numeric fields, or '__count'."},
                "graph_mode": {"type": "string", "enum": ["bar", "line", "pie"]},
            },
            "required": ["model", "view_type"],
        },
    },
    "list_actions": {
        "risk": "read",
        "description": "List the server actions the administrator allows the assistant to run on a model.",
        "parameters": {"type": "object", "properties": {"model": _MODEL}, "required": ["model"]},
    },
    "search_knowledge": {
        "risk": "read",
        "when": "_has_collections",
        "description": "Search the organisation's knowledge collections (documents, policies, product information). Use it for questions the database records cannot answer. Cite the sources you use by their number, like [1].",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to look for, in the user's words."},
                "collection": {"type": "string", "description": "Name of one collection; leave empty to search all."},
            },
            "required": ["query"],
        },
    },
    "list_attachments": {
        "risk": "read",
        "description": "List the files attached to a record.",
        "parameters": {
            "type": "object",
            "properties": {"model": _MODEL, "id": {"type": "integer"}},
            "required": ["model", "id"],
        },
    },
    "read_attachment": {
        "risk": "read",
        "description": "Read the text of an attached file (PDF, Word, text). Audio recordings are transcribed. Long files come in parts: call again with next_offset.",
        "parameters": {
            "type": "object",
            "properties": {
                "attachment_id": {"type": "integer"},
                "offset": {"type": "integer", "description": "Character to start from. Default 0."},
            },
            "required": ["attachment_id"],
        },
    },
    "find_duplicates": {
        "risk": "read",
        "description": "Find records that look like duplicates of a contact or a lead (same e-mail, phone or a very similar name). Suggest merging to the user; never merge or delete yourself.",
        "parameters": {
            "type": "object",
            "properties": {"model": _MODEL, "id": {"type": "integer"}},
            "required": ["model", "id"],
        },
    },
    "stalled_deals": {
        "risk": "read",
        "requires": "crm.lead",
        "description": "List open opportunities with no update and no planned activity for a number of days, with the revenue at stake.",
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "Days without movement. Default 14."},
                "only_mine": {"type": "boolean", "description": "Only the user's own opportunities."},
            },
        },
    },
    "accounting_summary": {
        "risk": "read",
        "requires": "account.move",
        "description": "Figures of a period computed by Odoo: invoiced, billed, amounts still open and overdue, best customers. Use it for any accounting narrative.",
        "parameters": {
            "type": "object",
            "properties": {
                "date_from": {"type": "string", "description": "YYYY-MM-DD"},
                "date_to": {"type": "string", "description": "YYYY-MM-DD"},
            },
            "required": ["date_from", "date_to"],
        },
    },
    "check_bill": {
        "risk": "read",
        "requires": "account.move",
        "description": "Check a vendor bill: possible duplicates, unusual amount for this vendor, missing taxes, odd dates, a matching purchase order, and the accounts and taxes this vendor's bills usually use.",
        "parameters": {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]},
    },
    "create_record": {
        "risk": "write",
        "description": "Create one record. The user reviews the values before anything is saved.",
        "parameters": {"type": "object", "properties": {"model": _MODEL, "values": _VALUES}, "required": ["model", "values"]},
    },
    "update_record": {
        "risk": "write",
        "description": "Change fields of one or several records. The user reviews the change before anything is saved.",
        "parameters": {
            "type": "object",
            "properties": {"model": _MODEL, "ids": _IDS, "values": _VALUES},
            "required": ["model", "ids", "values"],
        },
    },
    "archive_records": {
        "risk": "write",
        "description": "Archive records (they can be restored).",
        "parameters": {"type": "object", "properties": {"model": _MODEL, "ids": _IDS}, "required": ["model", "ids"]},
    },
    "delete_records": {
        "risk": "destructive",
        "description": "Delete records for good. Prefer archive_records when the model can be archived.",
        "parameters": {"type": "object", "properties": {"model": _MODEL, "ids": _IDS}, "required": ["model", "ids"]},
    },
    "log_note": {
        "risk": "write",
        "description": "Log an internal note on a record. Only colleagues see it.",
        "parameters": {
            "type": "object",
            "properties": {"model": _MODEL, "id": {"type": "integer"}, "body": {"type": "string"}},
            "required": ["model", "id", "body"],
        },
    },
    "schedule_activity": {
        "risk": "write",
        "description": "Schedule a to-do on a record for a user.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "id": {"type": "integer"},
                "summary": {"type": "string"},
                "note": {"type": "string"},
                "date_deadline": {"type": "string", "description": "YYYY-MM-DD. Default: today."},
                "user_id": {"type": "integer", "description": "Assignee. Default: the current user."},
            },
            "required": ["model", "id", "summary"],
        },
    },
    "send_message": {
        "risk": "external",
        "description": "Send a message on a record to its followers and optional extra contacts. They receive it by e-mail.",
        "parameters": {
            "type": "object",
            "properties": {
                "model": _MODEL,
                "id": {"type": "integer"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "partner_ids": {"type": "array", "items": {"type": "integer"}, "description": "Extra contacts (res.partner ids)."},
            },
            "required": ["model", "id", "body"],
        },
    },
    "hand_off": {
        "risk": "read",
        "description": "Ask another assistant that is better suited to part of the request. It answers from what it can look up; it cannot change data. Pass everything it needs in the request.",
        "parameters": {
            "type": "object",
            "properties": {
                "assistant": {"type": "string", "description": "Name of the assistant."},
                "request": {"type": "string", "description": "What to ask, with the needed context."},
            },
            "required": ["assistant", "request"],
        },
    },
    "run_server_action": {
        "risk": "external",
        "description": "Run a server action from list_actions on records.",
        "parameters": {
            "type": "object",
            "properties": {"action_id": {"type": "integer"}, "model": _MODEL, "ids": _IDS},
            "required": ["action_id", "model", "ids"],
        },
    },
}


class ToolError(Exception):
    """A tool refused its arguments; the message is sent back to the model."""


class AiKitToolbox(models.AbstractModel):
    _name = "ai.kit.toolbox"
    _description = "AI Kit Toolbox"

    # ------------------------------------------------------------------
    # Entry points
    # ------------------------------------------------------------------

    @api.model
    def _catalog(self, assistant=None):
        """Tools the current user may be offered, keyed by the name the model calls them by.

        :param assistant: custom assistant whose configuration narrows the list
        :returns: ``{key: {"risk", "auto", "tool_id", "description", "parameters"}}``
        """
        chain = self.env.context.get("ai_kit_handoff_chain") or ()
        # An assistant consulted by another one only looks things up.
        read_only = bool(chain) or (assistant and assistant.approval == "read_only")
        always_ask = bool(assistant) and assistant.approval == "ask"
        selected = None
        if assistant and assistant.tool_mode == "none":
            selected = set()
        elif assistant and assistant.tool_mode == "selected":
            selected = set(assistant.tool_ids.mapped("key"))
        catalog = {}
        for key, tool in self.env["ai.kit.tool"]._by_key().items():
            definition = TOOL_DEFS[key]
            if key == "hand_off":
                targets = assistant.handoff_ids.filtered(lambda target: target.state == "published") if assistant else ()
                if not targets or len(chain) >= MAX_HANDOFF_DEPTH:
                    continue
            elif selected is not None and key not in selected:
                continue
            if read_only and definition["risk"] != "read":
                continue
            if definition.get("when") and not getattr(self, definition["when"])():
                continue
            description = definition["description"]
            if key == "search_knowledge":
                names = self._knowledge_collections(assistant)[:12].mapped(
                    lambda collection: f"{collection.name} ({collection.description.strip()[:120]})"
                    if collection.description else collection.name
                )
                description += " Collections: " + "; ".join(names) + "."
            elif key == "hand_off":
                description += " Assistants: " + "; ".join(
                    f"{target.name} ({target.description})" if target.description else target.name
                    for target in targets
                ) + "."
            catalog[key] = {
                "risk": definition["risk"],
                "auto": tool.policy == "auto" and not always_ask,
                "tool_id": tool.id,
                "description": description,
                "parameters": definition["parameters"],
            }
        for tool in self.env["ai.kit.mcp.tool"]._offered(assistant):
            if read_only and tool.risk != "read":
                continue
            catalog[tool._tool_key()] = {
                "risk": tool.risk,
                "auto": tool.risk == "read" and tool.policy == "auto" and not always_ask,
                "tool_id": False,
                "description": tool._description_for_model(),
                "parameters": tool.input_schema or {"type": "object", "properties": {}},
            }
        return catalog

    @api.model
    def _get_tool_specs(self, assistant=None):
        """Neutral definitions of the tools the current user may be offered."""
        return [
            {"name": key, "description": entry["description"], "parameters": entry["parameters"]}
            for key, entry in self._catalog(assistant).items()
        ]

    @api.model
    def _knowledge_collections(self, assistant=None):
        """Collections a search may cover: the assistant's own when it has some, else all the user can read."""
        Collection = self.env["ai.kit.collection"]
        if assistant and assistant.collection_ids:
            return Collection.search([("id", "in", assistant.collection_ids.ids)])
        return Collection.search([])

    @api.model
    def _has_collections(self):
        return bool(self.env["ai.kit.collection"].search_count([("source_ids.chunk_count", ">", 0)], limit=1))

    @api.model
    def _handle_calls(self, message, round_index, lead_text, calls):
        """Record the calls of one model round and run those that need no approval.

        :returns: ``(tool_messages, client_payloads, waiting)``
        """
        conversation = message.conversation_id
        catalog = self._catalog(conversation.assistant_id)
        scenario = conversation.scenario_id
        mocks = scenario._mock_results() if scenario else {}
        # Tools that cite sources number them after those the answer already has.
        toolbox = self.with_context(ai_kit_message_id=message.id)
        # sudo: calls are bookkeeping rows; users may read their own but never write them.
        Call = self.env["ai.kit.tool.call"].sudo()
        records = Call
        for index, call in enumerate(calls):
            key = call["name"]
            entry = catalog.get(key)
            vals = {
                "message_id": message.id,
                "round": round_index,
                "sequence": index,
                "call_ref": call["id"] or f"call_{round_index}_{index}",
                "tool_key": key,
                "tool_id": entry["tool_id"] if entry else False,
                "arguments": call["arguments"] or {},
                "provider_meta": call.get("meta") or {},
                "lead_text": lead_text if index == 0 else False,
                "risk": entry["risk"] if entry else "read",
                "name": key,
            }
            try:
                if not entry:
                    raise ToolError(f"Unknown tool {key!r}.")
                if call["arguments"] is None:
                    raise ToolError("The arguments were not valid JSON. Call the tool again with a JSON object.")
                prepared = self._prepare(key, call["arguments"])
            except ToolError as error:
                vals.update(state="failed", result=f"Error: {error}", summary=str(error)[:200])
                records |= Call.create(vals)
                continue
            vals.update(
                name=prepared["title"], arguments=prepared["args"], preview=prepared.get("preview") or {},
                can_undo=prepared.get("can_undo", False), res_model=prepared.get("res_model"),
                res_ids=prepared.get("res_ids") or [],
            )
            if scenario and (key in mocks or vals["risk"] != "read"):
                # A test run never changes data: scripted results stand in, changes are only recorded.
                vals.update(
                    state="done" if key in mocks else "cancelled",
                    result=mocks.get(key) or TEST_RUN_RESULT,
                    summary=self.env._("Scripted result (test run)") if key in mocks
                    else self.env._("Proposed, not carried out (test run)"),
                    can_undo=False,
                )
                records |= Call.create(vals)
                continue
            record = Call.create(vals)
            records |= record
            # A program connected from outside never changes data without the user's approval in Odoo.
            if vals["risk"] == "read" or (entry["auto"] and conversation.origin != "mcp"):
                record._run(toolbox, auto=vals["risk"] != "read")
            else:
                self.env["ai.kit.audit.entry"]._log("proposed", record)
        waiting = any(record.state == "pending" for record in records)
        tool_messages = [
            {"role": "tool", "tool_call_id": record.call_ref, "name": record.tool_key, "content": record.result or ""}
            for record in records
        ]
        return tool_messages, records._to_client(), waiting

    @api.model
    def _prepare(self, key, args):
        """Validate the arguments of a call before it runs or is shown for approval.

        :returns: ``{"title", "args", "preview", "can_undo", "res_model", "res_ids"}``
        :raises ToolError: when the call cannot be carried out as asked
        """
        if not isinstance(args, dict):
            raise ToolError("The arguments must be a JSON object.")
        if key not in TOOL_DEFS:
            return self.env["ai.kit.mcp.tool"]._from_key(key)._prepare_call(args)
        missing = [name for name in TOOL_DEFS[key]["parameters"].get("required", ()) if args.get(name) in (None, "")]
        if missing:
            raise ToolError(f"Missing arguments: {', '.join(missing)}.")
        prepare = getattr(self, f"_prepare_{key}", None)
        if prepare:
            try:
                return prepare(args)
            except AccessError:
                raise ToolError("The user is not allowed to do this.") from None
        model = args.get("model")
        title = key.replace("_", " ").capitalize()
        if isinstance(model, str) and model in self.env:
            title = f"{title}: {self.env[model]._description}"
        return {"title": title, "args": args, "res_model": model if isinstance(model, str) else False}

    @api.model
    def _execute(self, key, args):
        """Run a prepared call as the current user, inside a savepoint.

        :returns: ``(ok, outcome)``; ``outcome`` holds ``result``, ``summary`` and, on
            success, optional ``res_model``, ``res_ids``, ``undo`` and ``client_action``
        """
        try:
            with self.env.cr.savepoint():
                if key in TOOL_DEFS:
                    outcome = getattr(self, f"_tool_{key}")(args)
                else:
                    outcome = self.env["ai.kit.mcp.tool"]._from_key(key)._call(args)
                # Constraints and computed fields must fail inside the savepoint, not later.
                self.env.flush_all()
        except ToolError as error:
            return False, {"result": f"Error: {error}", "summary": str(error)[:200]}
        except AccessError:
            message = "The user is not allowed to access this data."
            return False, {"result": f"Error: {message}", "summary": message}
        except (UserError, ValidationError) as error:
            return False, {"result": f"Error: Odoo refused: {error}", "summary": str(error)[:200]}
        except Exception:  # noqa: BLE001 - arguments come from a model; any failure must go back to it as text
            _logger.exception("AI Kit tool %s failed", key)
            message = "The tool failed unexpectedly."
            return False, {"result": f"Error: {message}", "summary": message}
        text = json.dumps(outcome["result"], ensure_ascii=False, default=str)
        if len(text) > MAX_RESULT_LENGTH:
            text = text[:MAX_RESULT_LENGTH] + "… (truncated; narrow the request)"
        return True, dict(outcome, result=text)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _model(self, name, operation="read"):
        if not isinstance(name, str) or name not in self.env:
            raise ToolError(f"Unknown model {name!r}. Use find_models to look it up.")
        Model = self.env[name]
        if Model._abstract or Model._transient:
            raise ToolError(f"{name} is not a business document.")
        if name in UNREADABLE_MODELS or name.startswith(UNREADABLE_PREFIXES):
            raise ToolError(f"{name} is not available to the assistant.")
        if operation != "read" and name.startswith(UNWRITABLE_PREFIXES):
            raise ToolError(f"The assistant may not change {name}.")
        if self.env["ai.kit.engine"]._blocked_fields(name)[0]:
            raise ToolError(f"The administrator excluded {name} from AI.")
        if not Model.has_access(operation):
            raise ToolError(f"The user is not allowed to {operation} {Model._description} records.")
        return Model

    @api.model
    def _usable_fields(self, Model):
        """Description of the fields the user may read and the assistant may see."""
        engine = self.env["ai.kit.engine"]
        blocked = engine._blocked_fields(Model._name)[1]
        info = Model.fields_get(attributes=["string", "type", "relation", "selection", "required", "readonly", "store"])
        return {
            name: description
            for name, description in info.items()
            if name not in blocked
            and name in Model._fields
            and not engine._is_sensitive_field(Model._fields[name])
        }

    @api.model
    def _records(self, Model, ids, operation="read"):
        if isinstance(ids, int) and not isinstance(ids, bool):
            ids = [ids]
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise ToolError("Give the record ids as a list of integers.")
        if len(ids) > MAX_WRITE_RECORDS:
            raise ToolError(f"At most {MAX_WRITE_RECORDS} records at a time.")
        records = Model.browse(ids).exists()
        if len(records) != len(set(ids)):
            raise ToolError(f"Some records do not exist: {sorted(set(ids) - set(records.ids))}.")
        if not records.has_access(operation):
            raise ToolError(f"The user is not allowed to {operation} these records.")
        return records

    @api.model
    def _domain(self, Model, domain, usable):
        if domain in (None, False, ""):
            return []
        if not isinstance(domain, list):
            raise ToolError("The domain must be a JSON list of conditions.")
        cleaned = []
        for item in domain:
            if isinstance(item, str):
                if item not in ("&", "|", "!"):
                    raise ToolError(f"Unknown domain operator {item!r}.")
                cleaned.append(item)
            elif isinstance(item, list) and len(item) == 3 and isinstance(item[0], str):
                self._check_path(Model, item[0], usable)
                cleaned.append((item[0], item[1], item[2]))
            else:
                raise ToolError("Each condition must be [field, operator, value].")
        try:
            Domain(cleaned).validate(Model)
        except (ValueError, TypeError, KeyError, AccessError) as error:
            raise ToolError(f"Invalid domain: {error}") from None
        return cleaned

    @api.model
    def _check_path(self, Model, path, usable):
        """Validate every step of a dotted field path: a filter must not look into
        models or fields the assistant may not see, even without returning them."""
        names = path.split(".")
        for position, name in enumerate(names):
            last = position == len(names) - 1
            if name == "id":
                if not last:
                    raise ToolError(f"Invalid field path {path!r}.")
                return
            if name not in usable:
                raise ToolError(f"Unknown or unavailable field {name!r} on {Model._name}.")
            if last:
                return
            description = usable[name]
            if description["type"] in ("date", "datetime") and position == len(names) - 2:
                # A date part such as create_date.month_number, validated by the ORM.
                return
            if not description.get("relation"):
                raise ToolError(f"{name!r} on {Model._name} does not lead to another document.")
            Model = self._model(description["relation"])
            usable = self._usable_fields(Model)

    @api.model
    def _field_names(self, names, usable, default):
        if not names:
            return default
        if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
            raise ToolError("fields must be a list of technical field names.")
        unknown = [name for name in names if name not in usable]
        if unknown:
            raise ToolError(f"Unknown or unavailable fields: {', '.join(unknown)}. Use describe_model.")
        return names

    @api.model
    def _default_fields(self, Model, usable):
        names = [name for name in (Model._rec_name, *PREFERRED_FIELDS) if name and name in usable]
        return list(dict.fromkeys(names))

    @api.model
    def _serialize(self, records, names, usable):
        rows = []
        for record in records:
            row = {"id": record.id, "display_name": record.display_name}
            for name in names:
                value = record[name]
                field_type = usable[name]["type"]
                if field_type == "many2one":
                    value = {"id": value.id, "name": value.display_name} if value else None
                elif field_type in ("many2many", "one2many"):
                    value = {"count": len(value), "ids": value.ids[:20]}
                elif field_type == "html":
                    value = html2plaintext(value or "").strip()[:MAX_TEXT_LENGTH]
                elif field_type in ("char", "text"):
                    value = (value or "")[:MAX_TEXT_LENGTH]
                elif field_type in ("binary", "image"):
                    continue
                elif field_type in ("date", "datetime"):
                    value = str(value) if value else None
                row[name] = value
            rows.append(row)
        return rows

    @api.model
    def _coerce(self, Model, usable, name, value):
        """Turn a value proposed by a model into one the ORM accepts (JSON-friendly)."""
        if name not in usable:
            raise ToolError(f"Unknown or unavailable field {name!r} on {Model._name}. Use describe_model.")
        description = usable[name]
        field_type = description["type"]
        if field_type not in WRITABLE_TYPES:
            raise ToolError(f"Field {name!r} ({field_type}) cannot be set by the assistant.")
        if description.get("readonly") and not Model._fields[name].inverse and Model._fields[name].compute:
            raise ToolError(f"Field {name!r} is computed and cannot be set.")
        if field_type == "boolean":
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "y")
            return bool(value)
        if value in (None, False, ""):
            return False
        try:
            if field_type in ("char", "text", "html"):
                return str(value)
            if field_type == "integer":
                return int(value)
            if field_type in ("float", "monetary"):
                return float(value)
            if field_type == "date":
                return fields.Date.to_string(fields.Date.to_date(str(value)[:10]))
            if field_type == "datetime":
                return fields.Datetime.to_string(fields.Datetime.to_datetime(str(value).replace("T", " ")[:19]))
        except (ValueError, TypeError):
            raise ToolError(f"{value!r} is not a valid value for {name!r} ({field_type}).") from None
        if field_type == "selection":
            options = description.get("selection") or []
            for option_key, label in options:
                if value == option_key or str(value).lower() in (str(option_key).lower(), str(label).lower()):
                    return option_key
            raise ToolError(f"{value!r} is not an option of {name!r}. Options: {[key for key, _label in options]}.")
        Comodel = self.env[description["relation"]]
        if field_type == "many2one":
            return self._resolve_record(Comodel, name, value).id
        if not isinstance(value, list):
            value = [value]
        return [self._resolve_record(Comodel, name, item).id for item in value]

    @api.model
    def _resolve_record(self, Comodel, name, value):
        if isinstance(value, dict):
            value = value.get("id")
        if isinstance(value, int) and not isinstance(value, bool):
            record = Comodel.browse(value).exists()
            if not record or not record.has_access("read"):
                raise ToolError(f"No {Comodel._description} with id {value} for {name!r}.")
            return record
        if isinstance(value, str) and value.strip():
            matches = Comodel.search([(Comodel._rec_name or "display_name", "=ilike", value.strip())], limit=3)
            if len(matches) == 1:
                return matches
            if not matches:
                raise ToolError(f"No {Comodel._description} named {value!r} for {name!r}. Search {Comodel._name} first.")
            raise ToolError(
                f"Several {Comodel._description} records are named {value!r} "
                f"(ids {matches.ids}). Give the id for {name!r}."
            )
        raise ToolError(f"{value!r} is not a valid value for {name!r}.")

    @api.model
    def _values(self, Model, values):
        if not isinstance(values, dict) or not values:
            raise ToolError("values must be a non-empty JSON object keyed by field name.")
        usable = self._usable_fields(Model)
        return {name: self._coerce(Model, usable, name, value) for name, value in values.items()}, usable

    @api.model
    def _display(self, usable, name, value):
        """Text shown to the user for a coerced value."""
        description = usable[name]
        field_type = description["type"]
        if field_type == "boolean":
            return self.env._("Yes") if value else self.env._("No")
        if value in (None, False, "", []):
            return ""
        if field_type == "many2one":
            return self.env[description["relation"]].browse(value).display_name or ""
        if field_type == "many2many":
            return ", ".join(self.env[description["relation"]].browse(value).mapped("display_name"))
        if field_type == "selection":
            return dict(description.get("selection") or []).get(value, value)
        if field_type == "html":
            return html2plaintext(value).strip()
        return str(value)

    @api.model
    def _current(self, records, name, usable):
        """``(text, raw)`` of a field across records; text is ``(varies)`` when they differ."""
        engine = self.env["ai.kit.engine"]
        texts = {engine._format_value(record, records._fields[name]) for record in records}
        if usable[name]["type"] == "boolean":
            texts = {self.env._("Yes") if record[name] else self.env._("No") for record in records}
        return texts.pop() if len(texts) == 1 else self.env._("(varies)")

    @api.model
    def _value_rows(self, usable, values, records=None):
        rows = []
        for name, value in values.items():
            description = usable[name]
            rows.append({
                "key": name,
                "target": "values",
                "label": description["string"],
                "type": description["type"],
                "selection": description.get("selection") or [],
                "editable": description["type"] in EDITABLE_TYPES,
                "value": html2plaintext(value).strip() if description["type"] == "html" and value else value,
                "before": self._current(records, name, usable) if records else "",
                "after": self._display(usable, name, value),
            })
        return rows

    @api.model
    def _to_write(self, usable, values):
        return {
            name: [Command.set(value or [])] if usable[name]["type"] == "many2many" else value
            for name, value in values.items()
        }

    @api.model
    def _text_row(self, key, label, value, field_type="text", editable=True):
        return {
            "key": key, "target": "args", "label": label, "type": field_type, "selection": [],
            "editable": editable, "value": value, "before": "", "after": value or "",
        }

    @api.model
    def _names(self, records):
        return [{"id": record.id, "name": record.display_name} for record in records[:20]]

    @api.model
    def _thread_record(self, args):
        Model = self._model(args.get("model"), "read")
        record = self._records(Model, args.get("id"), "read")
        if "message_ids" not in record._fields:
            raise ToolError(f"{Model._description} records have no discussion.")
        return record

    # ------------------------------------------------------------------
    # Read tools
    # ------------------------------------------------------------------

    @api.model
    def _tool_find_models(self, args):
        query = str(args.get("query") or "").strip()
        # sudo: model names are not secret, but only administrators may read ir.model.
        found = self.env["ir.model"].sudo().search(
            ["|", ("name", "ilike", query), ("model", "ilike", query), ("transient", "=", False)], limit=60,
        )
        rows = []
        for model in found:
            if model.model not in self.env:
                continue
            Model = self.env[model.model]
            if (
                Model._abstract or model.model in UNREADABLE_MODELS
                or model.model.startswith(UNREADABLE_PREFIXES) or not Model.has_access("read")
            ):
                continue
            rows.append({"model": model.model, "name": model.name})
        return {"result": rows[:25], "summary": self.env._("%s models found", len(rows[:25]))}

    @api.model
    def _tool_describe_model(self, args):
        Model = self._model(args.get("model"))
        usable = self._usable_fields(Model)
        described = []
        size = 0
        left_out = 0
        # Stored fields first: they are the ones that can be searched and grouped.
        ordered = sorted(usable.items(), key=lambda item: not item[1].get("store"))
        for name, description in ordered:
            if name in models.MAGIC_COLUMNS and name != "create_date":
                continue
            row = {"name": name, "label": description["string"], "type": description["type"]}
            if description.get("relation"):
                row["relation"] = description["relation"]
            if description.get("selection"):
                options = [key for key, _label in description["selection"]]
                row["options"] = options[:MAX_DESCRIBED_OPTIONS]
                if len(options) > MAX_DESCRIBED_OPTIONS:
                    row["more_options"] = len(options) - MAX_DESCRIBED_OPTIONS
            if description.get("required"):
                row["required"] = True
            if description.get("readonly"):
                row["readonly"] = True
            if not description.get("store"):
                row["searchable"] = False
            size += len(json.dumps(row, ensure_ascii=False)) + 2
            # A description cut in the middle would be unreadable: stop at whole fields.
            if len(described) >= MAX_DESCRIBED_FIELDS or size > MAX_DESCRIPTION_LENGTH:
                left_out += 1
                continue
            described.append(row)
        result = {
            "model": Model._name,
            "name": Model._description,
            "fields": described,
            "actions": self._allowed_actions(Model._name),
        }
        if left_out:
            result["fields_not_listed"] = left_out
        return {
            "result": result,
            "summary": self.env._("%s fields", len(described)),
            "res_model": Model._name,
        }

    @api.model
    def _tool_search_records(self, args):
        Model = self._model(args.get("model"))
        usable = self._usable_fields(Model)
        domain = self._domain(Model, args.get("domain"), usable)
        names = self._field_names(args.get("fields"), usable, self._default_fields(Model, usable))
        order = args.get("order") or None
        if order and (not isinstance(order, str) or not ORDER_RE.match(order.strip())):
            raise ToolError("order must look like 'field desc, other_field'.")
        if order and any(part.split()[0] not in usable and part.split()[0] != "id" for part in order.split(",")):
            raise ToolError("order uses an unknown field.")
        limit = args.get("limit")
        limit = min(max(limit, 1), MAX_SEARCH_LIMIT) if isinstance(limit, int) else DEFAULT_SEARCH_LIMIT
        offset = args.get("offset") if isinstance(args.get("offset"), int) and args["offset"] > 0 else 0
        records = Model.search(domain, limit=limit, offset=offset, order=order)
        total = Model.search_count(domain) if offset or len(records) == limit else len(records)
        return {
            "result": {"model": Model._name, "total": total, "records": self._serialize(records, names, usable)},
            "summary": self.env._("%(count)s of %(total)s records", count=len(records), total=total),
            "res_model": Model._name,
            "res_ids": records.ids,
        }

    @api.model
    def _tool_read_record(self, args):
        Model = self._model(args.get("model"))
        usable = self._usable_fields(Model)
        record = self._records(Model, args.get("id"))
        default = [
            name for name, description in usable.items()
            if description.get("store") and name not in models.MAGIC_COLUMNS
            and description["type"] not in ("binary", "image")
        ][:60]
        names = self._field_names(args.get("fields"), usable, default)
        return {
            "result": self._serialize(record, names, usable)[0],
            "summary": record.display_name,
            "res_model": Model._name,
            "res_ids": record.ids,
        }

    @api.model
    def _specs(self, specs, usable, allowed_suffixes, what):
        if not specs:
            return []
        if not isinstance(specs, list):
            raise ToolError(f"{what} must be a list.")
        cleaned = []
        for spec in specs:
            if spec == "__count":
                cleaned.append(spec)
                continue
            match = SPEC_RE.match(spec) if isinstance(spec, str) else None
            if not match or match.group(1) not in usable:
                raise ToolError(f"Unknown or unavailable field in {what}: {spec!r}.")
            if match.group(2) and match.group(2) not in allowed_suffixes:
                raise ToolError(f"{spec!r}: use one of {', '.join(allowed_suffixes)} after the colon.")
            cleaned.append(spec)
        return cleaned

    @api.model
    def _tool_aggregate_records(self, args):
        Model = self._model(args.get("model"))
        usable = self._usable_fields(Model)
        domain = self._domain(Model, args.get("domain"), usable)
        group_by = self._specs(args.get("group_by"), usable, GRANULARITIES, "group_by")
        measures = self._specs(args.get("measures"), usable, AGGREGATORS, "measures") or ["__count"]
        if any(":" not in measure and measure != "__count" for measure in measures):
            raise ToolError("Each measure needs an aggregator, for example 'amount_total:sum'.")
        limit = args.get("limit") if isinstance(args.get("limit"), int) and args["limit"] > 0 else 80
        try:
            groups = Model._read_group(
                domain, groupby=group_by, aggregates=measures, limit=min(limit, 200), order=args.get("order") or None,
            )
        except (ValueError, KeyError) as error:
            raise ToolError(f"Invalid aggregation: {error}") from None
        rows = []
        for group in groups:
            row = {}
            for spec, value in zip([*group_by, *measures], group):
                if isinstance(value, models.BaseModel):
                    value = value.display_name if value else None
                elif value is not None and not isinstance(value, (int, float, str, bool)):
                    value = str(value)
                row[spec] = value
            rows.append(row)
        return {
            "result": {"model": Model._name, "groups": rows},
            "summary": self.env._("%s groups", len(rows)) if group_by else self.env._("Totals computed"),
            "res_model": Model._name,
        }

    @api.model
    def _tool_open_view(self, args):
        Model = self._model(args.get("model"))
        usable = self._usable_fields(Model)
        view_type = args.get("view_type")
        if view_type not in VIEW_TYPES:
            raise ToolError(f"view_type must be one of {', '.join(VIEW_TYPES)}.")
        domain = self._domain(Model, args.get("domain"), usable)
        group_by = self._specs(args.get("group_by"), usable, GRANULARITIES, "group_by")
        column_group_by = self._specs(args.get("column_group_by"), usable, GRANULARITIES, "column_group_by")
        measures = [
            measure.split(":")[0] for measure in self._specs(args.get("measures"), usable, AGGREGATORS, "measures")
        ]
        title = str(args.get("title") or Model._description)[:120]
        context = {}
        action = {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": Model._name,
            "views": [[False, view_type]],
            "domain": [list(item) if isinstance(item, tuple) else item for item in domain],
            "target": "current",
        }
        if view_type == "form":
            if args.get("record_id"):
                action["res_id"] = self._records(Model, args["record_id"]).id
        elif view_type == "pivot":
            context = {
                "pivot_row_groupby": group_by, "pivot_column_groupby": column_group_by,
                "pivot_measures": measures or ["__count"],
            }
        elif view_type == "graph":
            context = {"graph_groupbys": group_by, "graph_mode": args.get("graph_mode") or "bar"}
            if measures:
                context["graph_measure"] = measures[0]
        elif group_by:
            context = {"group_by": group_by}
        action["context"] = context
        return {
            "result": {"opened": view_type, "title": title},
            "summary": self.env._("Opened: %s", title),
            "res_model": Model._name,
            "client_action": action,
        }

    @api.model
    def _allowed_actions(self, model_name):
        # sudo: users cannot read server actions; only those an administrator flagged are listed.
        actions = self.env["ir.actions.server"].sudo().search([
            ("ai_kit_allowed", "=", True), ("model_id.model", "=", model_name),
        ])
        user_groups = self.env.user.all_group_ids
        return [
            {"id": action.id, "name": action.name}
            for action in actions
            if not action.group_ids or action.group_ids & user_groups
        ]

    @api.model
    def _tool_list_actions(self, args):
        Model = self._model(args.get("model"))
        actions = self._allowed_actions(Model._name)
        return {"result": actions, "summary": self.env._("%s actions", len(actions)), "res_model": Model._name}

    # ------------------------------------------------------------------
    # Knowledge and files
    # ------------------------------------------------------------------

    @api.model
    def _citation(self, ref, passage):
        """What the client needs to show a source and open it."""
        return {
            "ref": ref,
            "chunk_id": passage["chunk_id"],
            "title": passage["title"],
            "collection": passage["collection"],
            "excerpt": passage["content"][:240],
            "res_model": passage["res_model"],
            "res_id": passage["res_id"],
            "attachment_id": passage["attachment_id"],
            "url": passage["url"],
        }

    @api.model
    def _tool_search_knowledge(self, args):
        message = self.env["ai.kit.message"].browse(self.env.context.get("ai_kit_message_id")).exists()
        collections = self._knowledge_collections(message.conversation_id.assistant_id)
        wanted = str(args.get("collection") or "").strip()
        if wanted:
            named = collections.filtered(lambda collection: wanted.lower() in collection.name.lower())
            if not named:
                raise ToolError(f"No collection named {wanted!r}. Available: {collections.mapped('name')}.")
            collections = named
        passages = collections._retrieve(str(args.get("query") or ""))
        citations = list(message.citations or [])
        known = {citation["chunk_id"]: citation["ref"] for citation in citations}
        sources = []
        for passage in passages:
            ref = known.get(passage["chunk_id"])
            if not ref:
                ref = len(citations) + 1
                citations.append(self._citation(ref, passage))
            sources.append({"source": ref, "title": passage["title"], "text": passage["content"]})
        if message:
            message.citations = citations
        return {
            "result": {
                "sources": sources,
                "how_to_cite": "Put the source number in square brackets after each statement, for example [1].",
            } if sources else {"sources": [], "note": "Nothing in the knowledge collections matches."},
            "summary": self.env._("%s passages found", len(sources)),
        }

    @api.model
    def _attachment(self, attachment_id):
        if not isinstance(attachment_id, int) or isinstance(attachment_id, bool):
            raise ToolError("attachment_id must be an integer. Use list_attachments.")
        attachment = self.env["ir.attachment"].browse(attachment_id).exists()
        if not attachment:
            raise ToolError(f"No attachment with id {attachment_id}.")
        attachment.check_access("read")
        if attachment.res_model:
            # The file is as confidential as the document it belongs to.
            self._model(attachment.res_model)
        return attachment

    @api.model
    def _tool_list_attachments(self, args):
        Model = self._model(args.get("model"))
        record = self._records(Model, args.get("id"))
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", Model._name), ("res_id", "=", record.id)], order="id desc", limit=40,
        )
        return {
            "result": [
                {"attachment_id": attachment.id, "name": attachment.name, "type": attachment.mimetype, "size": attachment.file_size}
                for attachment in attachments
            ],
            "summary": self.env._("%s files", len(attachments)),
            "res_model": Model._name,
            "res_ids": record.ids,
        }

    @api.model
    def _tool_read_attachment(self, args):
        attachment = self._attachment(args.get("attachment_id"))
        text = self.env["ai.kit.media"]._attachment_text(attachment)
        offset = args.get("offset") if isinstance(args.get("offset"), int) and args["offset"] > 0 else 0
        part = text[offset:offset + MAX_FILE_PART]
        result = {"name": attachment.name, "total_characters": len(text), "text": part}
        if offset + len(part) < len(text):
            result["next_offset"] = offset + len(part)
        return {"result": result, "summary": attachment.name}

    @api.model
    def _tool_hand_off(self, args):
        message = self.env["ai.kit.message"].browse(self.env.context.get("ai_kit_message_id")).exists()
        current = message.conversation_id.assistant_id
        chain = tuple(self.env.context.get("ai_kit_handoff_chain") or ())
        wanted = str(args.get("assistant") or "").strip().lower()
        targets = current.handoff_ids.filtered(lambda target: target.state == "published")
        target = targets.filtered(lambda t: t.name.lower() == wanted)[:1] \
            or targets.filtered(lambda t: wanted and wanted in t.name.lower())[:1]
        if not target:
            raise ToolError(f"No such assistant. Available: {targets.mapped('name')}.")
        if len(chain) >= MAX_HANDOFF_DEPTH or target.id in chain or target == current:
            raise ToolError("This request was already handed over; answer with what you have.")
        # sudo: only AI Kit sets where a conversation comes from; it is then used as the user.
        conversation = self.env["ai.kit.conversation"].sudo().create({
            "assistant_id": target.id, "origin": "handoff", "name": f"{current.name} → {target.name}",
            "user_id": self.env.uid, "company_id": self.env.company.id,
        }).with_env(self.env(context=dict(self.env.context, ai_kit_handoff_chain=(*chain, current.id))))
        answer = conversation.send_message(str(args.get("request") or ""))["messages"][-1]
        return {
            "result": {"assistant": target.name, "answer": answer["content"]},
            "summary": self.env._("Answered by %s", target.name),
        }

    # ------------------------------------------------------------------
    # Business packs
    # ------------------------------------------------------------------

    @api.model
    def _tool_find_duplicates(self, args):
        Model = self._model(args.get("model"))
        record = self._records(Model, args.get("id"))
        result = self.env["ai.kit.pack"]._find_duplicates(record, self._usable_fields(Model))
        return {
            "result": result,
            "summary": self.env._("%s possible duplicates", len(result["duplicates"])),
            "res_model": Model._name,
            "res_ids": [row["id"] for row in result["duplicates"]],
        }

    @api.model
    def _tool_stalled_deals(self, args):
        self._model("crm.lead")
        result = self.env["ai.kit.pack"]._stalled_deals(
            args.get("days") if isinstance(args.get("days"), int) else 14, bool(args.get("only_mine")),
        )
        return {
            "result": result,
            "summary": self.env._("%s stalled opportunities", result["count"]),
            "res_model": "crm.lead",
            "res_ids": [deal["id"] for deal in result["deals"]],
        }

    @api.model
    def _tool_accounting_summary(self, args):
        self._model("account.move")
        result = self.env["ai.kit.pack"]._accounting_summary(args.get("date_from"), args.get("date_to"))
        return {"result": result, "summary": self.env._("Figures computed"), "res_model": "account.move"}

    @api.model
    def _tool_check_bill(self, args):
        Move = self._model("account.move")
        bill = self._records(Move, args.get("id"))
        result = self.env["ai.kit.pack"]._check_bill(bill)
        return {
            "result": result,
            "summary": self.env._("%s warnings", len(result["warnings"])),
            "res_model": "account.move",
            "res_ids": bill.ids,
        }

    # ------------------------------------------------------------------
    # Write tools
    # ------------------------------------------------------------------

    @api.model
    def _prepare_create_record(self, args):
        Model = self._model(args.get("model"), "create")
        values, usable = self._values(Model, args.get("values"))
        return {
            "title": self.env._("Create %s", Model._description),
            "args": {"model": Model._name, "values": values},
            "preview": {"rows": self._value_rows(usable, values), "records": []},
            "can_undo": True,
            "res_model": Model._name,
        }

    @api.model
    def _tool_create_record(self, args):
        Model = self._model(args["model"], "create")
        values, usable = self._values(Model, args["values"])
        record = Model.create(self._to_write(usable, values))
        return {
            "result": {"created": {"id": record.id, "display_name": record.display_name}, **self._read_back(record, values, usable)},
            "summary": self.env._("Created %s", record.display_name),
            "res_model": Model._name,
            "res_ids": record.ids,
            "undo": {"op": "delete", "model": Model._name, "ids": record.ids},
        }

    @api.model
    def _prepare_update_record(self, args):
        Model = self._model(args.get("model"), "write")
        records = self._records(Model, args.get("ids"), "write")
        values, usable = self._values(Model, args.get("values"))
        title = (
            self.env._("Update %s", records.display_name) if len(records) == 1
            else self.env._("Update %(count)s %(model)s records", count=len(records), model=Model._description)
        )
        return {
            "title": title,
            "args": {"model": Model._name, "ids": records.ids, "values": values},
            "preview": {"rows": self._value_rows(usable, values, records), "records": self._names(records)},
            "can_undo": True,
            "res_model": Model._name,
            "res_ids": records.ids,
        }

    @api.model
    def _raw(self, record, name, usable):
        value = record[name]
        if usable[name]["type"] == "many2one":
            return value.id
        if usable[name]["type"] == "many2many":
            return value.ids
        if usable[name]["type"] in ("date", "datetime"):
            return str(value) if value else False
        return value

    @api.model
    def _read_back(self, records, values, usable):
        """Re-read what was written and report fields Odoo left with another value."""
        records.invalidate_recordset()
        adjusted = []
        for name, expected in values.items():
            field_type = usable[name]["type"]
            if field_type == "html":
                continue
            for record in records:
                actual = self._raw(record, name, usable)
                if field_type == "many2many":
                    same = set(actual) == set(expected or [])
                elif field_type in ("float", "monetary"):
                    same = abs((actual or 0.0) - (expected or 0.0)) < 0.005
                elif field_type == "datetime":
                    same = str(actual or "")[:19] == str(expected or "")[:19]
                else:
                    same = (actual or False) == (expected or False)
                if not same:
                    adjusted.append({"id": record.id, "field": name, "asked": expected, "saved": actual})
        return {"adjusted_by_odoo": adjusted} if adjusted else {}

    @api.model
    def _tool_update_record(self, args):
        Model = self._model(args["model"], "write")
        records = self._records(Model, args["ids"], "write")
        values, usable = self._values(Model, args["values"])
        before = {str(record.id): {name: self._raw(record, name, usable) for name in values} for record in records}
        records.write(self._to_write(usable, values))
        return {
            "result": {"updated": records.ids, **self._read_back(records, values, usable)},
            "summary": self.env._("Updated %s", records[:3].mapped("display_name")),
            "res_model": Model._name,
            "res_ids": records.ids,
            "undo": {"op": "restore", "model": Model._name, "values": before},
        }

    @api.model
    def _prepare_archive_records(self, args):
        Model = self._model(args.get("model"), "write")
        if "active" not in Model._fields:
            raise ToolError(f"{Model._description} records cannot be archived.")
        records = self._records(Model, args.get("ids"), "write")
        return {
            "title": self.env._("Archive %(count)s %(model)s", count=len(records), model=Model._description),
            "args": {"model": Model._name, "ids": records.ids},
            "preview": {"rows": [], "records": self._names(records)},
            "can_undo": True,
            "res_model": Model._name,
            "res_ids": records.ids,
        }

    @api.model
    def _tool_archive_records(self, args):
        prepared = self._prepare_archive_records(args)
        records = self.env[prepared["res_model"]].browse(prepared["res_ids"])
        records.action_archive()
        return {
            "result": {"archived": records.ids},
            "summary": self.env._("Archived %s records", len(records)),
            "res_model": records._name,
            "res_ids": records.ids,
            "undo": {"op": "unarchive", "model": records._name, "ids": records.ids},
        }

    @api.model
    def _prepare_delete_records(self, args):
        Model = self._model(args.get("model"), "unlink")
        records = self._records(Model, args.get("ids"), "unlink")
        return {
            "title": self.env._("Delete %(count)s %(model)s", count=len(records), model=Model._description),
            "args": {"model": Model._name, "ids": records.ids},
            "preview": {"rows": [], "records": self._names(records)},
            "can_undo": False,
            "res_model": Model._name,
            "res_ids": records.ids,
        }

    @api.model
    def _tool_delete_records(self, args):
        Model = self._model(args["model"], "unlink")
        records = self._records(Model, args["ids"], "unlink")
        names = records.mapped("display_name")
        records.unlink()
        return {
            "result": {"deleted": names},
            "summary": self.env._("Deleted %s records", len(names)),
            "res_model": Model._name,
        }

    @api.model
    def _prepare_log_note(self, args):
        record = self._thread_record(args)
        body = str(args.get("body") or "").strip()
        return {
            "title": self.env._("Log a note on %s", record.display_name),
            "args": {"model": record._name, "id": record.id, "body": body},
            "preview": {"rows": [self._text_row("body", self.env._("Note"), body)], "records": self._names(record)},
            "can_undo": False,
            "res_model": record._name,
            "res_ids": record.ids,
        }

    @api.model
    def _tool_log_note(self, args):
        record = self._thread_record(args)
        if not str(args.get("body") or "").strip():
            raise ToolError("The note is empty.")
        # plaintext2html escapes the text, so the body is safe markup.
        record.message_post(
            body=self.env["ai.kit.engine"]._mark_generated(plaintext2html(args["body"])),
            message_type="comment", subtype_xmlid="mail.mt_note",
        )
        return {
            "result": {"logged_on": record.display_name},
            "summary": self.env._("Note logged on %s", record.display_name),
            "res_model": record._name,
            "res_ids": record.ids,
        }

    @api.model
    def _prepare_send_message(self, args):
        record = self._thread_record(args)
        partners = self.env["res.partner"]
        if args.get("partner_ids"):
            partners = self._records(self.env["res.partner"], args["partner_ids"])
        body = str(args.get("body") or "").strip()
        subject = str(args.get("subject") or "").strip()
        recipients = (record.message_partner_ids | partners) - self.env.user.partner_id
        return {
            "title": self.env._("Send a message on %s", record.display_name),
            "args": {"model": record._name, "id": record.id, "subject": subject, "body": body, "partner_ids": partners.ids},
            "preview": {
                "rows": [
                    self._text_row(
                        "recipients", self.env._("Recipients"),
                        ", ".join(recipients.mapped("display_name")) or self.env._("Nobody follows this document"),
                        field_type="char", editable=False,
                    ),
                    self._text_row("subject", self.env._("Subject"), subject, field_type="char"),
                    self._text_row("body", self.env._("Message"), body),
                ],
                "records": self._names(record),
            },
            "can_undo": False,
            "res_model": record._name,
            "res_ids": record.ids,
        }

    @api.model
    def _tool_send_message(self, args):
        record = self._thread_record(args)
        if not str(args.get("body") or "").strip():
            raise ToolError("The message is empty.")
        partners = self.env["res.partner"]
        if args.get("partner_ids"):
            partners = self._records(self.env["res.partner"], args["partner_ids"])
        record.message_post(
            body=self.env["ai.kit.engine"]._mark_generated(plaintext2html(args["body"])),
            subject=args.get("subject") or False,
            message_type="comment", subtype_xmlid="mail.mt_comment", partner_ids=partners.ids,
        )
        return {
            "result": {"sent_on": record.display_name},
            "summary": self.env._("Message sent on %s", record.display_name),
            "res_model": record._name,
            "res_ids": record.ids,
        }

    @api.model
    def _prepare_schedule_activity(self, args):
        Model = self._model(args.get("model"), "read")
        record = self._records(Model, args.get("id"))
        if "activity_ids" not in record._fields:
            raise ToolError(f"{Model._description} records have no activities.")
        try:
            deadline = fields.Date.to_date(str(args["date_deadline"])[:10]) if args.get("date_deadline") else None
        except ValueError:
            raise ToolError("date_deadline must be YYYY-MM-DD.") from None
        deadline = deadline or fields.Date.context_today(self)
        user = self.env.user
        if args.get("user_id"):
            user = self._records(self.env["res.users"], args["user_id"])
        summary = str(args.get("summary") or "").strip()
        note = str(args.get("note") or "").strip()
        return {
            "title": self.env._("Schedule an activity on %s", record.display_name),
            "args": {
                "model": record._name, "id": record.id, "summary": summary, "note": note,
                "date_deadline": fields.Date.to_string(deadline), "user_id": user.id,
            },
            "preview": {
                "rows": [
                    self._text_row("summary", self.env._("Summary"), summary, field_type="char"),
                    self._text_row("date_deadline", self.env._("Due Date"), fields.Date.to_string(deadline), field_type="date"),
                    self._text_row("assignee", self.env._("Assigned To"), user.display_name, field_type="char", editable=False),
                    self._text_row("note", self.env._("Note"), note),
                ],
                "records": self._names(record),
            },
            "can_undo": True,
            "res_model": record._name,
            "res_ids": record.ids,
        }

    @api.model
    def _tool_schedule_activity(self, args):
        prepared = self._prepare_schedule_activity(args)["args"]
        record = self.env[prepared["model"]].browse(prepared["id"])
        activity = record.activity_schedule(
            "mail.mail_activity_data_todo", date_deadline=fields.Date.to_date(prepared["date_deadline"]),
            summary=prepared["summary"], note=plaintext2html(prepared["note"]) if prepared["note"] else False,
            user_id=prepared["user_id"],
        )
        return {
            "result": {"scheduled_on": record.display_name, "due": prepared["date_deadline"]},
            "summary": self.env._("Activity scheduled on %s", record.display_name),
            "res_model": record._name,
            "res_ids": record.ids,
            "undo": {"op": "delete", "model": "mail.activity", "ids": activity.ids},
        }

    @api.model
    def _prepare_run_server_action(self, args):
        Model = self._model(args.get("model"), "write")
        records = self._records(Model, args.get("ids"), "write")
        action = next((row for row in self._allowed_actions(Model._name) if row["id"] == args.get("action_id")), None)
        if not action:
            raise ToolError("This server action is not allowed for the assistant. Use list_actions.")
        return {
            "title": self.env._("Run \"%(action)s\" on %(count)s records", action=action["name"], count=len(records)),
            "args": {"action_id": action["id"], "model": Model._name, "ids": records.ids},
            "preview": {"rows": [], "records": self._names(records)},
            "can_undo": False,
            "res_model": Model._name,
            "res_ids": records.ids,
        }

    @api.model
    def _tool_run_server_action(self, args):
        prepared = self._prepare_run_server_action(args)
        ids = prepared["res_ids"]
        self.env["ir.actions.server"].browse(args["action_id"]).with_context(
            active_model=prepared["res_model"], active_ids=ids, active_id=ids[0],
        ).run()
        return {
            "result": {"ran_on": ids},
            "summary": prepared["title"],
            "res_model": prepared["res_model"],
            "res_ids": ids,
        }

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------

    @api.model
    def _undo(self, undo):
        """Reverse a change recorded by a write tool, as the current user."""
        Model = self.env[undo["model"]]
        if undo["op"] == "delete":
            Model.browse(undo["ids"]).exists().unlink()
        elif undo["op"] == "unarchive":
            Model.browse(undo["ids"]).exists().action_unarchive()
        elif undo["op"] == "restore":
            for res_id, values in undo["values"].items():
                record = Model.browse(int(res_id)).exists()
                if not record:
                    raise UserError(self.env._("A record changed by this action no longer exists."))
                record.write({
                    name: [Command.set(value or [])] if record._fields[name].type == "many2many" else value
                    for name, value in values.items()
                })
        self.env.flush_all()
