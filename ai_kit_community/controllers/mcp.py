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
import hmac
import json
import logging
from urllib.parse import urlsplit

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.tools import hmac as odoo_hmac

from ..models.ai_kit_toolbox import ToolError
from ..tools import mcp_client

_logger = logging.getLogger(__name__)

SERVER_INFO = {"name": "ai-kit-community", "title": "AI Kit for Odoo", "version": "1.0"}
EARLIER_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
INSTRUCTIONS = (
    "Tools act on an Odoo database with the access rights of the user the key belongs to. "
    "Call describe_model before using a document type. Tools that change data do not run: they "
    "create a request the user approves in Odoo; use approval_status to learn the outcome."
)
# Tools that only make sense inside the Odoo web client or would chain to other servers.
EXCLUDED_TOOLS = frozenset({"open_view", "hand_off"})
STATUS_TOOL = "approval_status"
STATUS_SCHEMA = {
    "type": "object",
    "properties": {"id": {"type": "integer", "description": "Approval id returned when the change was proposed."}},
    "required": ["id"],
}
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = -32700, -32600, -32601, -32602, -32603
HEADER_MISMATCH, UNSUPPORTED_VERSION = -32020, -32022
MAX_REQUEST_BYTES = 1024 * 1024


class _Refusal(Exception):
    """A protocol-level refusal: JSON-RPC error plus the HTTP status that goes with it."""

    def __init__(self, code, message, status=200, data=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.data = data


def _reply(body, status=200, headers=None):
    return request.make_response(
        json.dumps(body, ensure_ascii=False, default=str) if body is not None else "",
        headers=[("Content-Type", "application/json"), ("Cache-Control", "no-store"), *(headers or [])],
        status=status,
    )


def _error(request_id, code, message, status=200, data=None, headers=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return _reply({"jsonrpc": "2.0", "id": request_id, "error": error}, status, headers)


class AiKitMcpController(http.Controller):

    # ------------------------------------------------------------------
    # Tool surface
    # ------------------------------------------------------------------

    def _catalog(self, key):
        """Tools the key may call: the user's own, narrowed by the key's scope and model list."""
        env = request.env
        if not env.company.ai_kit_tools_enabled:
            return {}
        allowed_models = key._allowed_models()
        catalog = {}
        for name, entry in env["ai.kit.toolbox"]._catalog().items():
            if name in EXCLUDED_TOOLS or name.startswith("mcp_"):
                continue
            if key.scope == "read" and entry["risk"] != "read":
                continue
            if allowed_models and "model" not in entry["parameters"].get("properties", {}):
                continue
            catalog[name] = entry
        if key.scope == "write":
            catalog[STATUS_TOOL] = {
                "risk": "read",
                "description": "Tell whether a proposed change was approved, rejected or is still waiting, and its result.",
                "parameters": STATUS_SCHEMA,
            }
        return catalog

    def _tools_list(self, key):
        return {
            "tools": [
                {
                    "name": name,
                    "description": entry["description"],
                    "inputSchema": entry["parameters"],
                    "annotations": {
                        "readOnlyHint": entry["risk"] == "read",
                        "destructiveHint": entry["risk"] == "destructive",
                    },
                }
                for name, entry in self._catalog(key).items()
            ],
        }

    def _approval_status(self, arguments):
        call_id = arguments.get("id")
        call = request.env["ai.kit.tool.call"].search([
            ("id", "=", call_id if isinstance(call_id, int) and not isinstance(call_id, bool) else 0),
            ("user_id", "=", request.env.uid), ("conversation_id.origin", "=", "mcp"),
        ])
        if not call:
            return "No such approval.", True
        states = dict(call._fields["state"]._description_selection(request.env))
        return json.dumps({"id": call.id, "state": call.state, "status": states[call.state],
                           "result": call.result or ""}, ensure_ascii=False), False

    def _tools_call(self, key, params):
        name = params.get("name")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        catalog = self._catalog(key)
        if not isinstance(name, str) or name not in catalog:
            raise _Refusal(INVALID_PARAMS, f"Unknown tool: {name}")
        if not isinstance(arguments, dict):
            raise _Refusal(INVALID_PARAMS, "The arguments must be an object.")
        if name == STATUS_TOOL:
            text, is_error = self._approval_status(arguments)
            return {"content": [{"type": "text", "text": text}], "isError": is_error}
        allowed_models = key._allowed_models()
        if allowed_models and arguments.get("model") not in allowed_models:
            return {
                "content": [{"type": "text", "text": "This key is not allowed to use this document type."}],
                "isError": True,
            }
        env = request.env
        message = key.with_env(env)._message()
        _messages, payloads, _waiting = env["ai.kit.toolbox"]._handle_calls(
            message, 0, "", [{"id": "", "name": name, "arguments": arguments, "meta": {}}],
        )
        # sudo: reading the bookkeeping row of the call this user just made.
        call = env["ai.kit.tool.call"].sudo().browse(payloads[0]["id"])
        if call.state == "pending":
            text = json.dumps({
                "status": "waiting_for_approval",
                "approval_id": call.id,
                "note": f"{env.user.name} must approve this change in Odoo (AI Kit > Actions). "
                        f"Call {STATUS_TOOL} with this id to learn the outcome.",
            })
            return {"content": [{"type": "text", "text": text}], "isError": False}
        return {"content": [{"type": "text", "text": call.result or ""}], "isError": call.state != "done"}

    # ------------------------------------------------------------------
    # Protocol
    # ------------------------------------------------------------------

    def _session_id(self, key):
        return odoo_hmac(request.env(su=True), "ai_kit_community.mcp_session", str(key.id))

    def _dispatch(self, key, message):
        """Answer one JSON-RPC request. Returns ``(result, extra headers)``."""
        method = message.get("method")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        headers = request.httprequest.headers
        stateless = mcp_client.META_VERSION in meta
        if stateless:
            version = meta[mcp_client.META_VERSION]
            if version != mcp_client.STATELESS:
                raise _Refusal(UNSUPPORTED_VERSION, "Unsupported protocol version", 400, {
                    "supported": [mcp_client.STATELESS, mcp_client.SESSION], "requested": version,
                })
            if headers.get("MCP-Protocol-Version") != version or headers.get("Mcp-Method") != method:
                raise _Refusal(HEADER_MISMATCH, "The MCP headers do not match the request body.", 400)
            if not isinstance(meta.get(mcp_client.META_CAPABILITIES), dict):
                raise _Refusal(INVALID_PARAMS, "Client capabilities are missing.", 400)
            if method == "tools/call" and headers.get("Mcp-Name") != params.get("name"):
                raise _Refusal(HEADER_MISMATCH, "The Mcp-Name header does not match the tool name.", 400)
            if method == "server/discover":
                return {
                    "resultType": "complete",
                    "supportedVersions": [mcp_client.STATELESS, mcp_client.SESSION],
                    "capabilities": {"tools": {}},
                    "instructions": INSTRUCTIONS,
                    "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_INFO},
                }, []
        elif method == "initialize":
            wanted = params.get("protocolVersion")
            return {
                "protocolVersion": wanted if wanted in EARLIER_VERSIONS else mcp_client.SESSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
                "instructions": INSTRUCTIONS,
            }, [("Mcp-Session-Id", self._session_id(key))]
        else:
            session = headers.get("Mcp-Session-Id")
            if session and not hmac.compare_digest(session, self._session_id(key)):
                raise _Refusal(INVALID_REQUEST, "Unknown session; initialize again.", 404)
            if method == "ping":
                return {}, []
        if method == "tools/list":
            result = self._tools_list(key)
        elif method == "tools/call":
            result = self._tools_call(key, params)
        else:
            raise _Refusal(METHOD_NOT_FOUND, f"Method not found: {method}", 404 if stateless else 200)
        if stateless:
            result["resultType"] = "complete"
        return result, []

    @http.route("/ai_kit_community/mcp", type="http", auth="public", methods=["POST", "GET", "DELETE"], csrf=False,
                save_session=False)
    def mcp(self, **kwargs):
        """Model Context Protocol endpoint: one JSON-RPC message per POST, answered as JSON."""
        httprequest = request.httprequest
        if httprequest.method != "POST":
            return request.make_response("", headers=[("Allow", "POST")], status=405)
        origin = httprequest.headers.get("Origin")
        if origin and urlsplit(origin).netloc != httprequest.host:
            # A browser page on another site must not drive the endpoint with a key it obtained.
            return _error(None, INVALID_REQUEST, "Origin not allowed.", 403)
        authorization = httprequest.headers.get("Authorization") or ""
        scheme, _separator, secret = authorization.partition(" ")
        key = request.env["ai.kit.mcp.key"]._authenticate(secret.strip() if scheme.lower() == "bearer" else "")
        if not key:
            return _error(None, INVALID_REQUEST, "A valid access key is required.", 401,
                          headers=[("WWW-Authenticate", "Bearer")])
        wait = key._take_request()
        if wait:
            return _error(None, INVALID_REQUEST, "Too many requests.", 429, headers=[("Retry-After", str(wait))])
        try:
            raw = httprequest.get_data(cache=False)
            if len(raw) > MAX_REQUEST_BYTES:
                raise ValueError
            message = json.loads(raw)
        except ValueError:
            return _error(None, PARSE_ERROR, "The request is not valid JSON.", 400)
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return _error(None, INVALID_REQUEST, "Not a JSON-RPC 2.0 request.", 400)
        if "id" not in message:
            # Notifications are accepted and need no answer.
            return request.make_response("", status=202)
        request_id = message["id"]
        request.update_env(user=key.user_id.id, context=dict(
            request.env.context, allowed_company_ids=key.company_id.ids, lang=key.user_id.lang,
        ))
        env = request.env
        if env["ai.kit.engine"]._is_disabled() or not env.user.has_group(
            "ai_kit_community.ai_kit_community_group_user",
        ):
            return _error(request_id, INVALID_REQUEST, "AI Kit is not available for this user.", 403)
        try:
            result, headers = self._dispatch(key, message)
        except _Refusal as refusal:
            return _error(request_id, refusal.code, str(refusal), refusal.status, refusal.data)
        except (UserError, AccessError, ToolError) as error:
            return _error(request_id, INVALID_PARAMS, str(error))
        return _reply({"jsonrpc": "2.0", "id": request_id, "result": result}, headers=headers)
