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
"""Talks to an external Model Context Protocol server over HTTP.

Two generations of the protocol are spoken. The stateless one puts the version
and the client's capabilities in every request. The earlier one opens with an
``initialize`` exchange and may hand out a session identifier. With
``protocol="auto"`` the stateless form is tried first.

Nothing here touches the database.
"""
import json

from . import http_client, provider_errors
from .provider_errors import ProviderError

STATELESS = "2026-07-28"
SESSION = "2025-11-25"
CLIENT_INFO = {"name": "ai-kit-community", "version": "1.0"}
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_CLIENT = "io.modelcontextprotocol/clientInfo"
UNSUPPORTED_VERSION = -32022
MAX_BODY = 2 * 1024 * 1024
MAX_PAGES = 10
MAX_OUTPUT = 20_000


class McpError(Exception):
    """The server answered with an error; the message is safe to show to an administrator."""

    def __init__(self, message, code=None, status=None, data=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.data = data


def _decode(body, content_type, request_id):
    """Return the JSON-RPC message answering ``request_id`` from a JSON or event-stream body."""
    text = body.decode("utf-8", errors="replace")
    candidates = []
    if "text/event-stream" in (content_type or ""):
        data_lines = []
        for line in [*text.splitlines(), ""]:
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
            elif not line.strip() and data_lines:
                candidates.append("\n".join(data_lines))
                data_lines = []
    elif text.strip():
        candidates.append(text)
    fallback = None
    for candidate in candidates:
        try:
            message = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        if message.get("id") == request_id and ("result" in message or "error" in message):
            return message
        if "error" in message and message.get("id") is None:
            fallback = message
    return fallback


def _post(url, headers, message, timeout):
    status, response_headers, body = http_client.exchange(
        "POST", url,
        {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **headers},
        message, timeout, max_bytes=MAX_BODY,
    )
    answer = _decode(body, response_headers.get("content-type"), message.get("id")) if body else None
    return status, response_headers, answer


def _result(status, answer):
    if answer and "error" in answer:
        error = answer["error"] if isinstance(answer["error"], dict) else {}
        raise McpError(
            str(error.get("message") or "The server refused the request.")[:500],
            code=error.get("code"), status=status, data=error.get("data"),
        )
    if status in (401, 403):
        raise ProviderError(provider_errors.AUTH, "The server rejected the credentials.", status=status)
    if status >= 400 or not answer or not isinstance(answer.get("result"), dict):
        raise McpError(f"The server answered with status {status} and no usable result.", status=status)
    return answer["result"]


def _stateless(url, auth, method, params, timeout):
    params = dict(params or {})
    params["_meta"] = {META_VERSION: STATELESS, META_CAPABILITIES: {}, META_CLIENT: CLIENT_INFO}
    headers = {**auth, "MCP-Protocol-Version": STATELESS, "Mcp-Method": method}
    if method == "tools/call":
        headers["Mcp-Name"] = str(params.get("name") or "")
    status, _headers, answer = _post(
        url, headers, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout,
    )
    return _result(status, answer)


def _session(url, auth, method, params, timeout):
    status, headers, answer = _post(url, auth, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": SESSION, "capabilities": {}, "clientInfo": CLIENT_INFO},
    }, timeout)
    opened = _result(status, answer)
    version = str(opened.get("protocolVersion") or SESSION)
    session_headers = {**auth, "MCP-Protocol-Version": version}
    session_id = headers.get("mcp-session-id")
    if session_id:
        session_headers["Mcp-Session-Id"] = session_id
    _post(url, session_headers, {"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout)
    status, _headers, answer = _post(
        url, session_headers, {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}, timeout,
    )
    return _result(status, answer)


def request(url, auth, method, params=None, protocol="auto", timeout=30):
    """Send one request and return ``(result, protocol used)``.

    :param auth: headers carrying the credentials
    :param protocol: ``"auto"``, :data:`STATELESS` or :data:`SESSION`
    """
    if protocol == SESSION:
        return _session(url, auth, method, params, timeout), SESSION
    try:
        return _stateless(url, auth, method, params, timeout), STATELESS
    except McpError as error:
        # A server that knows the stateless form and refuses the request says so with its own
        # error codes; anything else from an "auto" server means it predates that form.
        speaks_stateless = error.code is not None and error.status in (None, 200)
        offers_session = error.code == UNSUPPORTED_VERSION and SESSION in ((error.data or {}).get("supported") or [])
        if protocol != "auto" or (speaks_stateless and not offers_session):
            raise
    return _session(url, auth, method, params, timeout), SESSION


def list_tools(url, auth, protocol="auto", timeout=30):
    """Return ``(tools, protocol used)``; each tool is the dictionary the server describes it with."""
    tools = []
    cursor = None
    for _page in range(MAX_PAGES):
        result, protocol = request(url, auth, "tools/list", {"cursor": cursor} if cursor else {}, protocol, timeout)
        tools.extend(tool for tool in result.get("tools") or [] if isinstance(tool, dict) and tool.get("name"))
        cursor = result.get("nextCursor")
        if not cursor:
            break
    return tools, protocol


def call_tool(url, auth, name, arguments, protocol="auto", timeout=60):
    """Run a tool and return ``(text, is_error)``; non-text content is described, not returned."""
    result, _protocol = request(url, auth, "tools/call", {"name": name, "arguments": arguments or {}}, protocol, timeout)
    parts = []
    for item in result.get("content") or []:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text":
            parts.append(str(item.get("text") or ""))
        else:
            parts.append(f"[{item.get('type') or 'content'} not shown]")
    if not parts and result.get("structuredContent") is not None:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False, default=str))
    return "\n".join(parts)[:MAX_OUTPUT], bool(result.get("isError"))
