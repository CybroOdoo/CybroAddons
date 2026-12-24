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

from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

NO_STORE = [("Cache-Control", "no-store")]


def _json(payload, status=200):
    return request.make_response(
        json.dumps(payload), [("Content-Type", "application/json; charset=utf-8"), *NO_STORE], status=status,
    )


class AiKitMediaController(http.Controller):

    @http.route("/ai_kit_community/transcribe", type="http", auth="user", methods=["POST"])
    def transcribe(self, audio=None, **kwargs):
        """Turn a recording made in the browser into text."""
        if audio is None or not hasattr(audio, "read"):
            return _json({"error": request.env._("No recording was received.")}, status=400)
        data = audio.read()
        try:
            text = request.env["ai.kit.media"]._transcribe(audio.filename or "recording.webm", audio.mimetype, data)
        except (UserError, AccessError) as error:
            return _json({"error": str(error)})
        return _json({"text": text})

    @http.route("/ai_kit_community/speech", type="http", auth="user", methods=["POST"])
    def speech(self, text="", **kwargs):
        """Read a text aloud. Answers 204 when no read-aloud model is set up, so the browser's voice is used."""
        try:
            spoken = request.env["ai.kit.media"]._speak(text)
        except (UserError, AccessError) as error:
            return _json({"error": str(error)}, status=409)
        if not spoken:
            return request.make_response("", NO_STORE, status=204)
        data, mime = spoken
        return request.make_response(data, [("Content-Type", mime or "audio/mpeg"), *NO_STORE])
