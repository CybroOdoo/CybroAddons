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

from odoo import api, http
from odoo.exceptions import AccessError, UserError
from odoo.http import request
from odoo.modules.registry import Registry

from ..tools import agent_loop

_logger = logging.getLogger(__name__)

STREAM_HEADERS = [
    ("Content-Type", "application/x-ndjson; charset=utf-8"),
    ("Cache-Control", "no-cache, no-transform"),
    # Ask reverse proxies not to buffer, or the answer arrives in one block.
    ("X-Accel-Buffering", "no"),
]


def _as_id(value):
    """Return ``value`` when it is a usable record id, else ``False``."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else False


def _line(payload):
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode()


def _finalize(dbname, uid, context, turn, run, status):
    """Persist the outcome of a streamed turn in a transaction of its own."""
    # Own cursor: the request transaction ended before streaming started.
    with Registry(dbname).cursor() as cr:
        env = api.Environment(cr, uid, context)
        return env["ai.kit.message"].browse(turn["assistant_message_id"])._finalize_stream(
            run.text, status, run.model_id, usage_event=run.usage, error=run.error,
            duration_ms=run.duration_ms, failures=run.failures, final_text=run.final_text,
            requests=run.requests, mask_map=run.masker.mapping if run.masker else None,
            tools_rejected=run.tools_rejected, limit_hit=run.limit_hit, trace=run.trace,
        )


def _tool_executor(dbname, uid, context, turn):
    """Return the callback that records and runs the tool calls of one model round."""

    def execute(round_index, round_text, calls):
        # Own cursor, committed on exit: each round of tool use is durable before the model continues.
        with Registry(dbname).cursor() as cr:
            env = api.Environment(cr, uid, dict(context, ai_kit_local=turn["local"]))
            message = env["ai.kit.message"].browse(turn["assistant_message_id"])
            return env["ai.kit.toolbox"]._handle_calls(
                message, turn["round_offset"] + round_index, round_text, calls,
            )

    return execute


def _stream_turn(dbname, uid, context, turn):
    """Yield NDJSON lines for one assistant answer, then store it."""
    yield _line({
        "type": "start",
        "conversation_id": turn["conversation_id"],
        "title": turn["title"],
        "user_message_id": turn["user_message_id"],
        "assistant_message_id": turn["assistant_message_id"],
        "warning": turn["warning"],
    })
    run = agent_loop.run_from_turn(turn, _tool_executor(dbname, uid, context, turn))
    status = None
    message = None
    try:
        try:
            for event in run.events():
                yield _line(event)
            if run.error:
                _logger.warning("AI Kit stream failed: %s (%s)", run.error.kind, run.error.detail)
        except GeneratorExit:
            # The client closed the connection: the user pressed stop or left the page.
            status = "stopped"
            raise
        finally:
            try:
                message = _finalize(dbname, uid, context, turn, run, status or run.status)
            except Exception:  # noqa: BLE001 - the stream must end cleanly whatever the storage error
                _logger.exception("AI Kit could not store the answer of message %s", turn["assistant_message_id"])
    except GeneratorExit:
        return
    if message is None:
        yield _line({"type": "error", "message": turn["save_error"]})
    else:
        yield _line({"type": "done", "message": message})


class AiKitChatController(http.Controller):

    @http.route("/ai_kit_community/chat/stream", type="http", auth="user", methods=["POST"])
    def chat_stream(self, payload="{}", **kwargs):
        """Answer a chat turn as a stream of newline-delimited JSON objects."""
        try:
            data = json.loads(payload)
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return request.make_response(_line({"type": "error", "message": request.env._("Invalid request.")}), STREAM_HEADERS, status=400)
        env = request.env
        try:
            # Savepoint: a refused turn must not leave an empty conversation behind.
            with env.cr.savepoint():
                Conversation = env["ai.kit.conversation"]
                if data.get("conversation_id"):
                    conversation = Conversation.browse(_as_id(data["conversation_id"])).exists()
                else:
                    conversation = Conversation.create({})
                if not conversation:
                    raise UserError(env._("This conversation no longer exists."))
                turn = conversation._prepare_turn(
                    data.get("text") if isinstance(data.get("text"), str) else "",
                    model_id=_as_id(data.get("model_id")),
                    context=data.get("context") if isinstance(data.get("context"), dict) else None,
                    regenerate=bool(data.get("regenerate")),
                    resume=bool(data.get("resume")),
                )
        except (UserError, AccessError) as error:
            return request.make_response(_line({"type": "error", "message": str(error)}), STREAM_HEADERS)
        # Translated now: no environment is left once the answer is being streamed.
        turn["save_error"] = env._("The answer could not be saved.")
        generator = _stream_turn(env.cr.dbname, env.uid, dict(env.context), turn)
        return request.make_response(generator, STREAM_HEADERS)
