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

from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon

USER_GROUP = "ai_kit_community.ai_kit_community_group_user"
MANAGER_GROUP = "ai_kit_community.ai_kit_community_group_manager"
ADMIN_GROUP = "ai_kit_community.ai_kit_community_group_admin"
HTTP_REQUEST = "odoo.addons.ai_kit_community.tools.http_client.requests.request"


def script(*steps):
    """Answers the mock provider plays in order, as its ``mock_reply``."""
    return json.dumps(list(steps))


def call(name, **arguments):
    """One scripted step in which the mock model calls a tool."""
    return {"text": "", "tool_calls": [{"name": name, "arguments": arguments}]}


class FakeResponse:
    """Stand-in for ``requests.Response`` covering what the transport reads."""

    def __init__(self, status_code=200, body=None, lines=None, headers=None, text=None):
        self.status_code = status_code
        self._body = body
        self._lines = lines or []
        self.headers = headers or {}
        self.text = text if text is not None else ("" if body is None else str(body))
        self.encoding = None
        self.closed = False

    def json(self):
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body

    def iter_lines(self, decode_unicode=False):
        yield from self._lines

    def close(self):
        self.closed = True


class AiKitCommon(BaseCommon):
    # Tests set records up as the superuser and switch user explicitly where access matters.
    _test_user_groups = ()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A database that already has budgets or defaults must not influence the tests.
        cls.env["ai.kit.budget"].search([]).action_archive()
        cls.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", False)
        cls.usd = cls.env.ref("base.USD")
        cls.provider = cls.env["ai.kit.provider"].create({
            "name": "Mock Provider",
            "preset": "mock",
            "mock_reply": "Mock answer",
        })
        cls.model = cls.env["ai.kit.model"].create({
            "provider_id": cls.provider.id,
            "name": "Mock Model",
            "code": "mock-model",
            "input_price": 2.0,
            "output_price": 10.0,
            "cached_price": 0.5,
        })
        cls.company.ai_kit_chat_model_id = cls.model
        cls.company.ai_kit_writing_model_id = False
        cls.cloud_provider = cls.env["ai.kit.provider"].create({
            "name": "Cloud Provider",
            "preset": "openai",
            "api_key": "sk-shared-secret",
            "max_retries": 0,
        })
        cls.cloud_model = cls.env["ai.kit.model"].create({
            "provider_id": cls.cloud_provider.id,
            "name": "Cloud Model",
            "code": "cloud-model",
            "input_price": 1.0,
            "output_price": 4.0,
        })
        common = {"company_id": cls.company.id, "company_ids": [(6, 0, cls.company.ids)]}
        cls.user_ai = new_test_user(cls.env, login="ai_user", groups=USER_GROUP, **common)
        cls.user_other = new_test_user(cls.env, login="ai_other", groups=USER_GROUP, **common)
        cls.user_manager = new_test_user(cls.env, login="ai_manager", groups=MANAGER_GROUP, **common)
        cls.user_admin = new_test_user(
            cls.env, login="ai_admin", groups=f"{ADMIN_GROUP},base.group_partner_manager", **common,
        )
        cls.user_plain = new_test_user(cls.env, login="ai_plain", groups="base.group_user", **common)
        cls.partner = cls.env["res.partner"].create({
            "name": "Context Partner",
            "email": "context@example.com",
            "comment": "<p>Prefers email contact</p>",
        })


def simple_pdf(text):
    """A one-page PDF showing ``text``, small enough to build by hand."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    content = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(content))
        content += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(content)
    content += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    content += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    content += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    return content


class AiKitMediaCommon(AiKitCommon):
    """Adds one mock model per non-chat purpose."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Model = cls.env["ai.kit.model"]
        cls.embedding_model = Model.create({
            "provider_id": cls.provider.id, "name": "Mock Embeddings", "code": "mock-embed",
            "purpose": "embedding", "input_price": 1.0,
        })
        cls.transcription_model = Model.create({
            "provider_id": cls.provider.id, "name": "Mock Transcriber", "code": "mock-whisper",
            "purpose": "transcription", "call_price": 0.01,
        })
        cls.speech_model = Model.create({
            "provider_id": cls.provider.id, "name": "Mock Voice", "code": "mock-tts", "purpose": "speech",
        })
        cls.image_model = Model.create({
            "provider_id": cls.provider.id, "name": "Mock Painter", "code": "mock-image",
            "purpose": "image", "call_price": 0.04,
        })
        cls.company.write({
            "ai_kit_embedding_model_id": False,
            "ai_kit_transcription_model_id": False,
            "ai_kit_speech_model_id": False,
            "ai_kit_image_model_id": False,
            "ai_kit_extraction_model_id": False,
        })
