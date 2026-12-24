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
import base64
import json
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import BaseCase, HttpCase, tagged

from odoo.addons.ai_kit_community.models.ai_kit_model import guess_purpose
from odoo.addons.ai_kit_community.tools import adapters, chat_runner, media_runner
from odoo.addons.ai_kit_community.tools.adapters import ChatOptions, Endpoint, get_adapter
from odoo.addons.ai_kit_community.tools.provider_errors import ProviderError

from .common import HTTP_REQUEST, AiKitMediaCommon, FakeResponse

PNG = base64.b64encode(media_runner.MOCK_PNG).decode()
IMAGE_MESSAGE = [{"role": "user", "content": "Read it", "files": [{"name": "bill.png", "mime": "image/png", "data": PNG}]}]
PDF_MESSAGE = [{"role": "user", "content": "Read it", "files": [{"name": "bill.pdf", "mime": "application/pdf", "data": "UERG"}]}]


def adapter(kind):
    return get_adapter(kind, Endpoint(base_url="https://api.example.com/v1", api_key="k"))


class TestMediaAdapters(BaseCase):

    def test_openai_embeddings(self):
        openai = adapter(adapters.OPENAI_COMPATIBLE)
        request = openai.embed_request("embed-1", ["one", "two"], dimensions=256)
        self.assertEqual(request.url, "https://api.example.com/v1/embeddings")
        self.assertEqual(request.payload, {"model": "embed-1", "input": ["one", "two"], "dimensions": 256})
        result = openai.parse_embeddings({
            "data": [{"index": 1, "embedding": [0.0, 1.0]}, {"index": 0, "embedding": [1.0, 0.0]}],
            "usage": {"prompt_tokens": 7},
        })
        self.assertEqual(result.vectors, [[1.0, 0.0], [0.0, 1.0]], "Vectors come back in the order of the texts")
        self.assertEqual(result.input_tokens, 7)

    def test_gemini_embeddings(self):
        gemini = adapter(adapters.GEMINI)
        request = gemini.embed_request("models/embed-g", ["one"])
        self.assertTrue(request.url.endswith("/v1beta/models/embed-g:batchEmbedContents"))
        self.assertEqual(request.payload["requests"][0], {
            "model": "models/embed-g", "content": {"parts": [{"text": "one"}]},
        })
        self.assertEqual(gemini.parse_embeddings({"embeddings": [{"values": [0.5, 0.5]}]}).vectors, [[0.5, 0.5]])

    def test_unsupported_interfaces_are_refused(self):
        anthropic = adapter(adapters.ANTHROPIC)
        for call in (
            lambda: anthropic.embed_request("m", ["x"]),
            lambda: anthropic.transcribe_request("m", "a.webm", "audio/webm", b"x"),
            lambda: anthropic.speech_request("m", "x"),
            lambda: anthropic.image_request("m", "x"),
        ):
            with self.assertRaises(ProviderError) as caught:
                call()
            self.assertEqual(caught.exception.kind, "unsupported")

    def test_files_in_the_three_formats(self):
        openai = adapter(adapters.OPENAI_COMPATIBLE).chat_request("m", IMAGE_MESSAGE, ChatOptions()).payload
        self.assertEqual(openai["messages"][0]["content"], [
            {"type": "text", "text": "Read it"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{PNG}"}},
        ])
        pdf = adapter(adapters.OPENAI_COMPATIBLE).chat_request("m", PDF_MESSAGE, ChatOptions()).payload
        self.assertEqual(pdf["messages"][0]["content"][1], {
            "type": "file", "file": {"filename": "bill.pdf", "file_data": "data:application/pdf;base64,UERG"},
        })
        anthropic = adapter(adapters.ANTHROPIC).chat_request("m", PDF_MESSAGE, ChatOptions()).payload
        self.assertEqual(anthropic["messages"][0]["content"], [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "UERG"}},
            {"type": "text", "text": "Read it"},
        ])
        gemini = adapter(adapters.GEMINI).chat_request("m", IMAGE_MESSAGE, ChatOptions()).payload
        self.assertEqual(gemini["contents"][0]["parts"], [
            {"inlineData": {"mimeType": "image/png", "data": PNG}}, {"text": "Read it"},
        ])

    def test_transcription_is_a_multipart_upload(self):
        request = adapter(adapters.OPENAI_COMPATIBLE).transcribe_request("whisper", "memo.webm", "audio/webm", b"abc", "fr")
        self.assertEqual(request.form, {"model": "whisper", "language": "fr"})
        self.assertEqual(request.upload, ("file", "memo.webm", b"abc", "audio/webm"))
        self.assertNotIn("Content-Type", request.headers, "The transport sets the multipart boundary")
        self.assertEqual(request.headers["Authorization"], "Bearer k")
        spec = chat_runner.CallSpec(kind=adapters.OPENAI_COMPATIBLE, model_code="whisper", endpoint=Endpoint("https://api.example.com/v1", "k"))
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, {"text": " Bonjour "})) as send:
            result = media_runner.transcribe(spec, "memo.webm", "audio/webm", b"abc")
        self.assertEqual(result.text, "Bonjour")
        self.assertEqual(send.call_args.kwargs["files"], {"file": ("memo.webm", b"abc", "audio/webm")})
        self.assertEqual(send.call_args.kwargs["data"], {"model": "whisper"})
        self.assertIsNone(send.call_args.kwargs["json"])

    def test_gemini_transcribes_through_chat(self):
        request = adapter(adapters.GEMINI).transcribe_request("gem", "memo.mp3", "audio/mpeg", b"abc")
        parts = request.payload["contents"][0]["parts"]
        self.assertEqual(parts[0], {"inlineData": {"mimeType": "audio/mpeg", "data": base64.b64encode(b"abc").decode()}})
        self.assertIn("transcript", parts[1]["text"])

    def test_speech_answers(self):
        openai = adapter(adapters.OPENAI_COMPATIBLE)
        self.assertEqual(openai.speech_request("tts", "Hello", "nova").payload, {
            "model": "tts", "input": "Hello", "voice": "nova", "response_format": "mp3",
        })
        self.assertEqual(openai.parse_speech(b"ID3", "audio/mpeg").mime, "audio/mpeg")
        with self.assertRaises(ProviderError):
            openai.parse_speech(b"", "audio/mpeg")
        body = json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {
            "mimeType": "audio/L16;codec=pcm;rate=16000", "data": base64.b64encode(b"\x01\x00" * 8).decode(),
        }}]}}]}).encode()
        spoken = adapter(adapters.GEMINI).parse_speech(body, "application/json")
        self.assertEqual(spoken.mime, "audio/wav")
        self.assertEqual(spoken.data[:4], b"RIFF")
        self.assertEqual(int.from_bytes(spoken.data[24:28], "little"), 16000, "The sampling rate is kept")

    def test_image_answers(self):
        openai = adapter(adapters.OPENAI_COMPATIBLE)
        self.assertEqual(openai.image_request("img", "A cat", "1024x1024").payload, {
            "model": "img", "prompt": "A cat", "n": 1, "size": "1024x1024",
        })
        self.assertEqual(openai.parse_image({"data": [{"b64_json": PNG}]}).data, media_runner.MOCK_PNG)
        self.assertEqual(openai.parse_image({"data": [{"url": "https://cdn.example.com/a.png"}]}), "https://cdn.example.com/a.png")
        with self.assertRaises(ProviderError):
            openai.parse_image({"data": []})
        gemini = adapter(adapters.GEMINI)
        self.assertEqual(gemini.image_request("img", "A cat").payload["generationConfig"], {"responseModalities": ["TEXT", "IMAGE"]})
        body = {"candidates": [{"content": {"parts": [{"text": "Here"}, {"inlineData": {"mimeType": "image/png", "data": PNG}}]}}]}
        self.assertEqual(gemini.parse_image(body).data, media_runner.MOCK_PNG)

    def test_image_links_must_be_https(self):
        spec = chat_runner.CallSpec(kind=adapters.OPENAI_COMPATIBLE, model_code="img", endpoint=Endpoint("https://api.example.com/v1", "k"), max_retries=0)
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, {"data": [{"url": "http://10.0.0.1/a.png"}]})):
            with self.assertRaises(ProviderError):
                media_runner.draw(spec, "A cat")

    def test_mock_embeddings_reflect_shared_words(self):
        spec = chat_runner.CallSpec(kind=chat_runner.MOCK, model_code="m")
        refund, policy, weather = media_runner.embed(spec, [
            "refund policy for returned goods", "our policy on refund requests", "sunny weather tomorrow",
        ]).vectors

        def dot(a, b):
            return sum(x * y for x, y in zip(a, b))

        self.assertGreater(dot(refund, policy), dot(refund, weather))
        self.assertAlmostEqual(dot(refund, refund), 1.0, places=5)

    def test_purpose_is_guessed_from_the_identifier(self):
        self.assertEqual(guess_purpose("text-embedding-3-small"), "embedding")
        self.assertEqual(guess_purpose("nomic-embed-text"), "embedding")
        self.assertEqual(guess_purpose("whisper-large-v3"), "transcription")
        self.assertEqual(guess_purpose("tts-1"), "speech")
        self.assertEqual(guess_purpose("gpt-image-1"), "image")
        self.assertEqual(guess_purpose("llama3.1:8b"), "chat")


@tagged("post_install", "-at_install")
class TestMedia(AiKitMediaCommon, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_ai.password = "ai_user_password"

    def test_model_selection_by_purpose(self):
        engine = self.env["ai.kit.engine"].with_user(self.user_ai)
        self.assertEqual(engine._select_model("knowledge"), self.embedding_model)
        self.assertEqual(engine._select_model("transcription"), self.transcription_model)
        self.assertEqual(engine._select_model("chat"), self.model, "Other purposes never answer a chat")
        config = engine.get_client_config()
        offered = {model["id"] for model in config["models"]}
        self.assertTrue({self.model.id, self.cloud_model.id} <= offered)
        self.assertFalse(offered & set((self.embedding_model | self.transcription_model | self.speech_model | self.image_model).ids))
        self.assertTrue(config["has_transcription"] and config["has_speech"] and config["has_image"])
        self.embedding_model.active = False
        self.assertFalse(engine._select_model("knowledge", raise_if_none=False))
        with self.assertRaises(UserError):
            engine._select_model("knowledge")

    def test_transcription_is_metered(self):
        self.provider.mock_reply = "Call the customer back on Monday."
        text = self.env["ai.kit.media"].with_user(self.user_ai)._transcribe("memo.webm", "audio/webm", b"sound")
        self.assertEqual(text, "Call the customer back on Monday.")
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)], limit=1)
        self.assertEqual((usage.feature, usage.model_id), ("transcription", self.transcription_model))
        self.assertAlmostEqual(usage.cost, 0.01, places=4, msg="Models billed per call are costed per call")

    def test_transcribe_route(self):
        self.provider.mock_reply = "Dictated text"
        self.authenticate("ai_user", "ai_user_password")
        response = self.url_open(
            "/ai_kit_community/transcribe", data={"csrf_token": self.csrf_token()},
            files={"audio": ("memo.webm", b"sound", "audio/webm")},
        )
        self.assertEqual(response.json(), {"text": "Dictated text"})
        empty = self.url_open(
            "/ai_kit_community/transcribe", data={"csrf_token": self.csrf_token()},
            files={"audio": ("memo.webm", b"", "audio/webm")},
        )
        self.assertIn("empty", empty.json()["error"])

    def test_speech_route_and_browser_fallback(self):
        self.authenticate("ai_user", "ai_user_password")
        response = self.url_open("/ai_kit_community/speech", data={"csrf_token": self.csrf_token(), "text": "Hello"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "audio/wav")
        self.assertEqual(response.content[:4], b"RIFF")
        self.speech_model.active = False
        response = self.url_open("/ai_kit_community/speech", data={"csrf_token": self.csrf_token(), "text": "Hello"})
        self.assertEqual(response.status_code, 204, "Without a model the browser's own voice is used")

    def test_media_routes_need_a_login(self):
        response = self.url_open("/ai_kit_community/speech", data={"text": "Hello"}, allow_redirects=False)
        self.assertNotEqual(response.status_code, 200)

    def test_generated_image_is_marked(self):
        self.user_ai.group_ids += self.env.ref("base.group_partner_manager")
        result = self.env["ai.kit.media"].with_user(self.user_ai).generate_image(
            "A blue chair", res_model="res.partner", res_id=self.partner.id,
        )
        attachment = self.env["ir.attachment"].browse(result["id"])
        self.assertTrue(attachment.ai_kit_generated)
        self.assertIn("AI-generated", attachment.name)
        self.assertIn("A blue chair", attachment.description)
        self.assertEqual((attachment.res_model, attachment.res_id), ("res.partner", self.partner.id))
        self.assertEqual(attachment.raw.content, media_runner.MOCK_PNG)
        self.assertIn("AI-generated image", result["alt"])
        self.assertIn(attachment.access_token, result["src"])
        usage = self.env["ai.kit.usage"].search([("user_id", "=", self.user_ai.id)], limit=1)
        self.assertEqual((usage.feature, usage.res_id), ("image", self.partner.id))
        self.assertAlmostEqual(usage.cost, 0.04, places=4)

    def test_image_needs_write_access_on_the_document(self):
        with self.assertRaises(AccessError):
            self.env["ai.kit.media"].with_user(self.user_ai).generate_image(
                "A blue chair", res_model="res.partner", res_id=self.partner.id,
            )
        with self.assertRaises(UserError):
            self.env["ai.kit.media"].with_user(self.user_ai).generate_image("A blue chair")

    def test_image_in_a_conversation(self):
        result = self.env["ai.kit.conversation"].with_user(self.user_ai).generate_image("A red bicycle")
        conversation = self.env["ai.kit.conversation"].browse(result["conversation_id"])
        self.assertEqual(conversation.user_id, self.user_ai)
        self.assertEqual(result["title"], "A red bicycle")
        answer = result["messages"][-1]
        self.assertEqual(len(answer["images"]), 1)
        image = self.env["ir.attachment"].browse(answer["images"][0]["id"])
        self.assertTrue(image.ai_kit_generated)
        self.assertEqual(image.with_user(self.user_ai).raw.content, media_runner.MOCK_PNG, "The owner can open the picture")
        with self.assertRaises(AccessError):
            image.with_user(self.user_other).raw.content  # noqa: B018 - reading is what must fail

    def test_local_path_makes_no_cloud_call(self):
        """Chat, embeddings and transcription on local servers: every request stays on this machine."""
        Provider = self.env["ai.kit.provider"]
        Model = self.env["ai.kit.model"]
        ollama = Provider.create({"name": "Local Ollama", "preset": "ollama", "max_retries": 0})
        whisper = Provider.create({
            "name": "Local Whisper", "preset": "custom", "base_url": "http://localhost:8000/v1",
            "is_local": True, "max_retries": 0,
        })
        chat = Model.create({"provider_id": ollama.id, "name": "Local chat", "code": "llama3.1", "supports_tools": False})
        embedding = Model.create({"provider_id": ollama.id, "name": "Local embed", "code": "nomic-embed-text", "purpose": "embedding"})
        transcriber = Model.create({"provider_id": whisper.id, "name": "Local whisper", "code": "whisper-small", "purpose": "transcription"})
        self.company.write({
            "ai_kit_chat_model_id": chat.id, "ai_kit_embedding_model_id": embedding.id,
            "ai_kit_transcription_model_id": transcriber.id,
        })
        self.assertTrue(self.env["ai.kit.engine"]._is_local_chain(chat))
        urls = []

        def answer(method, url, **kwargs):
            urls.append(url)
            if url.endswith("/embeddings"):
                return FakeResponse(200, {"data": [
                    {"index": index, "embedding": [1.0, float(index)]} for index in range(len(kwargs["json"]["input"]))
                ]})
            if url.endswith("/audio/transcriptions"):
                return FakeResponse(200, {"text": "What is the returns policy?"})
            return FakeResponse(200, {"choices": [{"message": {"content": "Thirty days [1]."}, "finish_reason": "stop"}]})

        collection = self.env["ai.kit.collection"].create({"name": "Local handbook"})
        source = self.env["ai.kit.source"].create({
            "name": "Returns", "collection_id": collection.id, "kind": "text",
            "text": "Customers may return any product within thirty days.",
        })
        with patch(HTTP_REQUEST, side_effect=answer):
            source.action_index()
            question = self.env["ai.kit.media"].with_user(self.user_ai)._transcribe("memo.webm", "audio/webm", b"sound")
            conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
            result = conversation.send_message(question, context={"collection_ids": collection.ids})
        self.assertEqual(source.state, "indexed")
        self.assertEqual(result["messages"][-1]["content"], "Thirty days [1].")
        self.assertEqual(result["messages"][-1]["citations"][0]["title"], "Returns")
        self.assertEqual(len(urls), 4, "Index, transcribe, embed the question, answer")
        self.assertTrue(all(url.startswith("http://localhost:") for url in urls), urls)
        usages = self.env["ai.kit.usage"].search([("model_id", "in", (chat | embedding | transcriber).ids)])
        self.assertEqual(set(usages.mapped("is_local")), {True})

    def test_data_flow_lists_every_feature(self):
        flow = self.env["ai.kit.provider"].with_user(self.user_admin).get_data_flow()
        features = {row["feature"]: row for row in flow["features"]}
        self.assertEqual(features["knowledge"]["model"], self.embedding_model.display_name)
        self.assertEqual(features["transcription"]["model"], self.transcription_model.display_name)
        self.assertEqual(features["extraction"]["model"], self.model.display_name, "Document reading falls back to the assistant model")
        self.assertTrue(features["image"]["is_local"])

    def test_kill_switch_stops_media(self):
        self.env["ir.config_parameter"].set_bool("ai_kit_community.disabled", True)
        with self.assertRaises(UserError):
            self.env["ai.kit.media"].with_user(self.user_ai)._transcribe("memo.webm", "audio/webm", b"sound")

    def test_provider_failure_is_logged_and_explained(self):
        self.transcription_model.active = False
        cloud = self.env["ai.kit.model"].create({
            "provider_id": self.cloud_provider.id, "name": "Cloud Whisper", "code": "whisper-1", "purpose": "transcription",
        })
        message = ""
        with patch(HTTP_REQUEST, return_value=FakeResponse(401, {"error": {"message": "bad key"}})):
            # Not assertRaises: it would roll back the usage row checked below.
            try:
                self.env["ai.kit.media"].with_user(self.user_ai)._transcribe("memo.webm", "audio/webm", b"sound")
            except UserError as error:
                message = str(error)
        self.assertIn("rejected the API key", message)
        usage = self.env["ai.kit.usage"].search([("model_id", "=", cloud.id)])
        self.assertEqual((usage.status, usage.error_kind, usage.cost), ("error", "auth", 0.0))
