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
from odoo import http
from odoo.http import request
from odoo.tools import consteq


class AiKitDigestController(http.Controller):

    def _digest_recipient(self, digest_id, user_id, token):
        """Return ``(digest, user)`` as superuser records when the signed link is valid."""
        # sudo: the visitor is not logged in; the signature in the link is what authorises the change.
        digest = request.env["ai.kit.digest"].sudo().browse(digest_id).exists()
        user = request.env["res.users"].sudo().browse(user_id).exists()
        if not digest or not user or not consteq(digest._token(user), token):
            return None, None
        return digest, user

    @http.route(
        "/ai_kit_community/digest/unsubscribe/<int:digest_id>/<int:user_id>/<string:token>",
        type="http", auth="public", methods=["GET", "POST"],
    )
    def digest_unsubscribe(self, digest_id, user_id, token, **kwargs):
        """Let a recipient leave a digest from the link in the message, after confirming."""
        digest, user = self._digest_recipient(digest_id, user_id, token)
        if not digest:
            return request.render("ai_kit_community.digest_unsubscribe", {"state": "invalid"}, status=404)
        if request.httprequest.method == "POST":
            digest.user_ids -= user
            return request.render("ai_kit_community.digest_unsubscribe", {"state": "done", "digest": digest})
        return request.render("ai_kit_community.digest_unsubscribe", {"state": "confirm", "digest": digest})
