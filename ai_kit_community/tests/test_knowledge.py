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
import io
import json
import socket
import zipfile
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import BaseCase, tagged

from odoo.addons.ai_kit_community.tools import similarity, web_fetch
from odoo.addons.ai_kit_community.tools.chunking import clean_text, split_text
from odoo.addons.ai_kit_community.tools.text_extract import UnsupportedFile, extract_text, html_to_text

from .common import HTTP_REQUEST, AiKitMediaCommon, FakeResponse, simple_pdf

RETURNS = (
    "Returns policy. Customers may return any product within thirty days of delivery. "
    "The refund is paid to the original payment method within five working days."
)
SHIPPING = "Shipping policy. Orders above two hundred euros ship free of charge inside the country."
HOLIDAYS = "Office calendar. The office is closed on public holidays and during the last week of December."


def docx(*paragraphs):
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    document = (
        '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


class TestKnowledgeHelpers(BaseCase):

    def test_split_respects_size_and_overlaps(self):
        text = "\n\n".join(f"Paragraph {index}. " + "word " * 60 for index in range(8))
        chunks = split_text(text, size=500, overlap=80)
        self.assertGreater(len(chunks), 4)
        self.assertTrue(all(len(chunk) <= 500 for chunk in chunks))
        self.assertIn("Paragraph 0.", chunks[0])
        self.assertIn("Paragraph 7.", chunks[-1])
        self.assertTrue(chunks[1].startswith("word"), "A passage starts with the end of the one before")
        self.assertEqual(split_text("Short text."), ["Short text."])
        self.assertEqual(split_text("   \n\n "), [])

    def test_split_cuts_text_without_any_break(self):
        chunks = split_text("x" * 2500, size=1000, overlap=0)
        self.assertEqual([len(chunk) for chunk in chunks], [1000, 1000, 500])

    def test_clean_text(self):
        self.assertEqual(clean_text("a \t b\x00\n\n\n\n  c  "), "a b\n\nc")

    def test_vectors_round_trip_and_rank(self):
        query = similarity.normalize([1.0, 1.0, 0.0])
        rows = [
            ("far", similarity.pack(similarity.normalize([0.0, 0.0, 1.0]))),
            ("near", similarity.pack(similarity.normalize([1.0, 0.9, 0.0]))),
            ("other size", similarity.pack([1.0, 0.0])),
            ("empty", None),
        ]
        matches = similarity.top_matches(query, rows, 5)
        self.assertEqual([key for key, _score in matches], ["near", "far"], "Vectors of another size are skipped")
        self.assertAlmostEqual(matches[0][1], 0.998, places=2)
        self.assertEqual(list(similarity.unpack(similarity.pack([0.5, 0.25]))), [0.5, 0.25])

    def test_fusion_prefers_passages_found_twice(self):
        self.assertEqual(similarity.fuse([["a", "b", "c"], ["c"]], 2), ["c", "a"])

    def test_text_extraction(self):
        self.assertEqual(extract_text(b"Plain \xc3\xa9", "text/plain"), "Plain é")
        self.assertIn("Refund within 30 days", extract_text(simple_pdf("Refund within 30 days"), "application/pdf"))
        self.assertEqual(extract_text(docx("First line", "Second line"), "", "policy.docx"), "First line\nSecond line")
        html = "<html><head><style>p{}</style></head><body><p>Hello</p><script>alert(1)</script><p>World</p></body></html>"
        self.assertEqual(clean_text(html_to_text(html)), "Hello\n\nWorld")
        with self.assertRaises(UnsupportedFile):
            extract_text(b"\x89PNG", "image/png")
        with self.assertRaises(UnsupportedFile):
            extract_text(b"not a pdf", "application/pdf")

    def test_private_addresses_are_never_fetched(self):
        for url in ("ftp://example.com/a", "http://127.0.0.1/admin", "http://10.0.0.8/", "http://[::1]/", "http://169.254.169.254/latest"):
            with self.assertRaises(web_fetch.FetchError, msg=url):
                web_fetch.check_public_url(url)

    def test_redirect_to_a_private_address_is_refused(self):
        public = [(2, 1, 6, "", ("93.184.216.34", 80))]
        private = [(2, 1, 6, "", ("192.168.1.10", 80))]
        redirect = FakeResponse(302, headers={"location": "http://intranet.example.com/secret"})
        redirect.is_redirect = True
        with patch.object(web_fetch.socket, "getaddrinfo", side_effect=[public, private]), \
                patch.object(web_fetch.requests.Session, "get", return_value=redirect) as get:
            with self.assertRaises(web_fetch.FetchError):
                web_fetch.fetch("http://www.example.com/help")
        self.assertEqual(get.call_count, 1, "The private hop is never requested")

    def test_a_name_that_resolves_differently_at_connection_time_is_refused(self):
        """The peer is checked on the socket itself, and nothing is sent to a private one."""
        server = socket.socket()
        self.addCleanup(server.close)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        connection = web_fetch._PublicConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        self.addCleanup(connection.close)
        with self.assertRaises(web_fetch.FetchError):
            connection.connect()
        accepted, _address = server.accept()
        self.addCleanup(accepted.close)
        accepted.settimeout(5)
        self.assertEqual(accepted.recv(1024), b"", "The connection is closed without a single byte sent")

    def test_an_unknown_peer_is_refused(self):
        class Socket:
            closed = False

            def __init__(self, peer):
                self.peer = peer

            def getpeername(self):
                if self.peer is None:
                    raise OSError("not connected")
                return (self.peer, 80)

            def close(self):
                self.closed = True

        for peer in (None, "10.0.0.5", "::ffff:192.168.1.4", "fe80::1%eth0", "169.254.169.254"):
            sock = Socket(peer)
            with self.assertRaises(web_fetch.FetchError, msg=peer):
                web_fetch._require_public_peer(sock)
            self.assertTrue(sock.closed, peer)
        public = Socket("93.184.216.34")
        web_fetch._require_public_peer(public)
        self.assertFalse(public.closed)

    def test_only_direct_connections_use_the_checked_transport(self):
        with web_fetch._session(False) as session:
            adapter = session.get_adapter("https://www.example.com/")
            self.assertIsInstance(adapter, web_fetch._PublicOnlyAdapter)
            pool = adapter.poolmanager.connection_from_url("https://www.example.com/")
            self.assertIs(pool.ConnectionCls, web_fetch._PublicTLSConnection)
            pool = adapter.poolmanager.connection_from_url("http://www.example.com/")
            self.assertIs(pool.ConnectionCls, web_fetch._PublicConnection)
        with web_fetch._session(True) as session:
            self.assertNotIsInstance(session.get_adapter("http://intranet/"), web_fetch._PublicOnlyAdapter)


@tagged("post_install", "-at_install")
class TestKnowledge(AiKitMediaCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.collection = cls.env["ai.kit.collection"].create({"name": "Handbook", "description": "Company policies"})
        Source = cls.env["ai.kit.source"]
        cls.returns = Source.create({"name": "Returns", "collection_id": cls.collection.id, "kind": "text", "text": RETURNS})
        cls.shipping = Source.create({"name": "Shipping", "collection_id": cls.collection.id, "kind": "text", "text": SHIPPING})
        cls.holidays = Source.create({"name": "Calendar", "collection_id": cls.collection.id, "kind": "text", "text": HOLIDAYS})
        cls.sources = cls.returns | cls.shipping | cls.holidays

    def index(self, sources=None):
        (sources or self.sources).action_index()

    def retrieve(self, question, user=None, collection=None):
        collection = (collection or self.collection).with_user(user or self.user_ai)
        return collection._retrieve(question)

    def usage_count(self, feature="knowledge"):
        return self.env["ai.kit.usage"].search_count([("feature", "=", feature)])

    # -- indexing ------------------------------------------------------

    def test_index_and_incremental_refresh(self):
        self.index()
        self.assertEqual(self.sources.mapped("state"), ["indexed"] * 3)
        chunks = self.returns.chunk_ids
        self.assertEqual(len(chunks), 1)
        self.assertEqual(self.collection.chunk_count, 3)
        self.assertFalse(chunks.embedding, "Without an embedding model nothing is embedded")
        self.assertIn("Keywords only", self.collection.search_mode)
        self.assertEqual(self.usage_count(), 0)

        self.returns._index()
        self.assertEqual(self.returns.chunk_ids, chunks, "Unchanged text keeps its passages")
        self.returns.text = RETURNS + " Opened software cannot be returned."
        self.assertEqual(self.returns.state, "pending")
        self.assertFalse(self.returns.chunk_ids, "A changed definition starts from scratch")
        self.index(self.returns)
        self.assertIn("Opened software", self.returns.chunk_ids.content)

    def test_embeddings_are_reused_until_the_text_changes(self):
        self.collection.embedding_model_id = self.embedding_model
        self.index()
        self.assertEqual(self.usage_count(), 3)
        self.assertTrue(all(self.sources.chunk_ids.mapped("embedding")))
        self.assertEqual(self.sources.chunk_ids.embedding_model_id, self.embedding_model)
        self.assertIn("built-in comparison", self.collection.search_mode)
        self.sources.action_index()
        self.assertEqual(self.usage_count(), 3, "Nothing is embedded twice")

    def test_changing_the_embedding_model_reindexes(self):
        self.collection.embedding_model_id = self.embedding_model
        self.index()
        other = self.embedding_model.copy({"code": "mock-embed-2", "name": "Other Embeddings"})
        self.collection.embedding_model_id = other
        self.assertEqual(set(self.sources.mapped("state")), {"pending"})
        self.assertFalse(self.sources.chunk_ids)
        self.index()
        self.assertEqual(self.sources.chunk_ids.embedding_model_id, other)

    def test_deleting_cascades(self):
        self.index()
        Chunk = self.env["ai.kit.chunk"]
        self.returns.unlink()
        self.assertEqual(Chunk.search_count([("collection_id", "=", self.collection.id)]), 2)
        self.collection.unlink()
        self.assertFalse(Chunk.search([("source_id", "in", self.sources.ids)]))

    def test_file_sources(self):
        Source = self.env["ai.kit.source"]
        pdf = Source.create({
            "name": "Warranty", "collection_id": self.collection.id, "kind": "file",
            "file": base64.b64encode(simple_pdf("Warranty lasts twenty four months")).decode(), "file_name": "warranty.pdf",
        })
        self.assertEqual((pdf.attachment_id.res_model, pdf.attachment_id.res_id), ("ai.kit.source", pdf.id))
        pdf.action_index()
        self.assertIn("twenty four months", pdf.chunk_ids.content)
        picture = Source.create({
            "name": "Photo", "collection_id": self.collection.id, "kind": "file",
            "file": base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode(), "file_name": "photo.png",
        })
        notification = picture.action_index()
        self.assertEqual(notification["params"]["type"], "danger")
        self.assertEqual(picture.state, "failed")
        self.assertIn("cannot be indexed", picture.error)

    def test_web_page_source(self):
        page = self.env["ai.kit.source"].create({
            "name": "Help page", "collection_id": self.collection.id, "kind": "url",
            "url": "https://www.example.com/help",
        })
        response = FakeResponse(200, headers={"content-type": "text/html; charset=utf-8"})
        response.is_redirect = False
        response.iter_content = lambda _size: [b"<html><body><h1>Help</h1><p>Call the support desk.</p></body></html>"]
        with patch("odoo.addons.ai_kit_community.tools.web_fetch.check_public_url"), \
                patch("odoo.addons.ai_kit_community.tools.web_fetch.requests.Session.get", return_value=response):
            page.action_index()
        self.assertIn("Call the support desk.", page.chunk_ids.content)
        local = self.env["ai.kit.source"].create({
            "name": "Intranet", "collection_id": self.collection.id, "kind": "url", "url": "http://127.0.0.1:8069/web",
        })
        local.action_index()
        self.assertIn("private network", local.error)

    def test_record_sources_follow_the_records(self):
        Partner = self.env["res.partner"]
        first = Partner.create({"name": "Knowledge Alpha", "comment": "<p>Sells garden furniture</p>", "ref": "KNOW"})
        second = Partner.create({"name": "Knowledge Beta", "comment": "<p>Sells office lamps</p>", "ref": "KNOW"})
        source = self.env["ai.kit.source"].create({
            "name": "Vendors", "collection_id": self.collection.id, "kind": "records",
            "model_id": self.env["ir.model"]._get_id("res.partner"),
            "field_ids": [(6, 0, self.env["ir.model.fields"]._get("res.partner", "comment").ids)],
            "domain": "[('ref', '=', 'KNOW')]",
        })
        source.action_index()
        chunks = source.chunk_ids
        self.assertEqual(sorted(chunks.mapped("res_id")), [first.id, second.id])
        self.assertIn("Sells garden furniture", chunks.filtered(lambda c: c.res_id == first.id).content)
        kept = chunks.filtered(lambda c: c.res_id == second.id)

        first.comment = "<p>Sells kitchen tables</p>"
        third = Partner.create({"name": "Knowledge Gamma", "comment": "<p>Sells curtains</p>", "ref": "KNOW"})
        source._index()
        self.assertIn(kept, source.chunk_ids, "An unchanged record keeps its passage")
        self.assertIn("kitchen tables", source.chunk_ids.filtered(lambda c: c.res_id == first.id).content)
        self.assertIn(third.id, source.chunk_ids.mapped("res_id"))

        second.unlink()
        source._index()
        self.assertEqual(sorted(source.chunk_ids.mapped("res_id")), [first.id, third.id])

    def test_scheduled_indexing(self):
        self.assertEqual(set(self.sources.mapped("state")), {"pending"})
        with patch.object(type(self.env["ir.cron"]), "_commit_progress", return_value=1.0):
            self.env["ai.kit.source"]._cron_index()
        self.assertEqual(set(self.sources.mapped("state")), {"indexed"})

    def test_data_rules_keep_data_out_of_the_index(self):
        Rule = self.env["ai.kit.data.rule"]
        model_id = self.env["ir.model"]._get_id("res.partner")
        Rule.create({
            "model_id": model_id, "mode": "local_only",
            "field_ids": [(6, 0, self.env["ir.model.fields"]._get("res.partner", "comment").ids)],
        })
        self.partner.ref = "RULED"
        source = self.env["ai.kit.source"].create({
            "name": "Contacts", "collection_id": self.collection.id, "kind": "records",
            "model_id": model_id, "domain": "[('ref', '=', 'RULED')]",
        })
        source.action_index()
        self.assertIn("Context Partner", source.chunk_ids.content)
        self.assertNotIn("Prefers email contact", source.chunk_ids.content, "Local-only fields are not indexed either")
        Rule.create({"model_id": model_id, "mode": "never"})
        source.action_reindex()
        source.action_index()
        self.assertEqual(source.state, "failed")
        self.assertIn("data rule", source.error)
        self.assertFalse(source.chunk_ids)

    # -- retrieval -----------------------------------------------------

    def test_keyword_retrieval(self):
        self.index()
        passages = self.retrieve("How many days do customers have to return a product?")
        self.assertEqual(passages[0]["title"], "Returns")
        self.assertIn("thirty days", passages[0]["content"])
        self.assertEqual(self.retrieve("zzzz qqqq"), [])
        self.assertEqual(self.retrieve("  "), [])

    def test_semantic_retrieval_without_pgvector(self):
        self.assertFalse(self.env["ai.kit.chunk"]._has_pgvector(), "This test covers the built-in comparison")
        self.collection.embedding_model_id = self.embedding_model
        self.index()
        before = self.usage_count()
        # No word of at least three letters is shared with a keyword index entry except through the vectors.
        with patch.object(type(self.collection), "_keyword_ids", return_value=[]):
            passages = self.retrieve("refund original payment method")
        self.assertEqual(passages[0]["title"], "Returns", "The closest vector wins without any keyword match")
        self.assertEqual(self.usage_count(), before + 1, "The question is embedded once")
        usage = self.env["ai.kit.usage"].search([("feature", "=", "knowledge")], limit=1)
        self.assertEqual(usage.user_id, self.user_ai, "Searching is metered on the person who asks")

    def test_hybrid_ranking_combines_both_searches(self):
        self.collection.embedding_model_id = self.embedding_model
        self.index()
        passages = self.retrieve("free shipping for orders inside the country")
        self.assertEqual(passages[0]["title"], "Shipping")
        self.assertEqual(len(passages), 3, "Every passage is a candidate through its vector")

    def test_pgvector_gives_the_same_ranking(self):
        Chunk = self.env["ai.kit.chunk"]
        if not Chunk._has_pgvector():
            self.skipTest("pgvector is not installed in this database")
        self.collection.embedding_model_id = self.embedding_model
        self.index()
        question = "refund original payment method"
        with patch.object(type(self.collection), "_keyword_ids", return_value=[]):
            with_extension = [passage["chunk_id"] for passage in self.retrieve(question)]
            with patch.object(type(Chunk), "_has_pgvector", return_value=False):
                built_in = [passage["chunk_id"] for passage in self.retrieve(question)]
        self.assertEqual(with_extension, built_in)

    def test_group_restricted_collection(self):
        self.index()
        self.collection.group_ids = self.env.ref("ai_kit_community.ai_kit_community_group_manager")
        Collection = self.env["ai.kit.collection"]
        # Other collections, such as the one shipped for HR policies, may exist in the database.
        mine = [("id", "=", self.collection.id)]
        self.assertFalse(Collection.with_user(self.user_ai).search(mine))
        self.assertEqual(Collection.with_user(self.user_manager).search(mine), self.collection)
        with self.assertRaises(AccessError):
            self.retrieve("return a product")
        self.assertTrue(self.retrieve("return a product", user=self.user_manager))
        offered = [row["id"] for row in Collection.with_user(self.user_ai).get_for_panel()]
        self.assertNotIn(self.collection.id, offered)

    def test_passages_follow_record_access(self):
        other_company = self.env["res.company"].create({"name": "Other Knowledge Company"})
        Partner = self.env["res.partner"]
        visible = Partner.create({"name": "Visible Vendor", "comment": "<p>Delivers zeppelin spare parts</p>", "ref": "ACL"})
        hidden = Partner.create({
            "name": "Hidden Vendor", "comment": "<p>Delivers zeppelin engines</p>", "ref": "ACL",
            "company_id": other_company.id,
        })
        source = self.env["ai.kit.source"].create({
            "name": "Vendors", "collection_id": self.collection.id, "kind": "records",
            "model_id": self.env["ir.model"]._get_id("res.partner"), "domain": "[('ref', '=', 'ACL')]",
        })
        source.action_index()
        self.assertEqual(sorted(source.chunk_ids.mapped("res_id")), sorted((visible | hidden).ids), "Everything is indexed")
        passages = self.retrieve("zeppelin")
        self.assertEqual([passage["res_id"] for passage in passages], [visible.id])
        self.assertEqual(passages[0]["title"], "Visible Vendor")
        self.assertEqual(passages[0]["res_model"], "res.partner")
        self.user_admin.company_ids += other_company
        both = self.collection.with_user(self.user_admin).with_context(
            allowed_company_ids=(self.company | other_company).ids,
        )._retrieve("zeppelin")
        self.assertEqual(sorted(passage["res_id"] for passage in both), sorted((visible | hidden).ids))

    def test_passages_of_an_excluded_model_are_dropped(self):
        self.partner.ref = "RULED"
        model_id = self.env["ir.model"]._get_id("res.partner")
        source = self.env["ai.kit.source"].create({
            "name": "Contacts", "collection_id": self.collection.id, "kind": "records",
            "model_id": model_id, "domain": "[('ref', '=', 'RULED')]",
        })
        source.action_index()
        self.assertTrue(self.retrieve("Context Partner"))
        self.env["ai.kit.data.rule"].create({"model_id": model_id, "mode": "never"})
        self.assertFalse(self.retrieve("Context Partner"), "A rule added later applies to what is already indexed")

    def test_users_cannot_read_passages_directly(self):
        self.index()
        with self.assertRaises(AccessError):
            self.env["ai.kit.chunk"].with_user(self.user_ai).search([])
        with self.assertRaises(AccessError):
            self.returns.with_user(self.user_ai).write({"text": "Changed"})
        self.assertEqual(self.returns.with_user(self.user_ai).name, "Returns")

    # -- in a conversation ---------------------------------------------

    def ask(self, text, user=None, **context):
        conversation = self.env["ai.kit.conversation"].with_user(user or self.user_ai).create({})
        result = conversation.send_message(text, context=context)
        return conversation, result["messages"]

    def test_grounded_answer_carries_citations(self):
        self.index()
        self.provider.mock_reply = "You have thirty days [1]."
        conversation, messages = self.ask("How long can a customer return a product?", collection_ids=self.collection.ids)
        self.assertEqual(conversation.collection_ids, self.collection)
        question = conversation.message_ids[0]
        self.assertIn("[1] Returns", question.source_text)
        citation = messages[-1]["citations"][0]
        self.assertEqual((citation["ref"], citation["title"], citation["collection"]), (1, "Returns", "Handbook"))
        self.assertIn("thirty days", citation["excerpt"])
        turn = conversation._provider_messages()
        self.assertIn("<sources>\n[1] Returns", turn[1]["content"])
        self.assertIn("cite it right after the statement", turn[0]["content"])
        self.assertNotIn("Answer only from the sources", turn[0]["content"])
        self.collection.is_strict = True
        self.assertIn("Answer only from the sources", conversation._provider_messages()[0]["content"])

    def test_collections_the_user_may_not_use_are_ignored(self):
        self.index()
        self.collection.group_ids = self.env.ref("ai_kit_community.ai_kit_community_group_manager")
        conversation, messages = self.ask("How long can a customer return a product?", collection_ids=self.collection.ids)
        self.assertFalse(conversation.collection_ids)
        self.assertFalse(conversation.message_ids[0].source_text)
        self.assertEqual(messages[-1]["citations"], [])

    def test_citation_never_points_to_a_hidden_record(self):
        other_company = self.env["res.company"].create({"name": "Other Knowledge Company"})
        hidden = self.env["res.partner"].create({
            "name": "Hidden Vendor", "comment": "<p>Delivers zeppelin engines</p>", "ref": "ACL",
            "company_id": other_company.id,
        })
        source = self.env["ai.kit.source"].create({
            "name": "Vendors", "collection_id": self.collection.id, "kind": "records",
            "model_id": self.env["ir.model"]._get_id("res.partner"), "domain": "[('ref', '=', 'ACL')]",
        })
        source.action_index()
        conversation, messages = self.ask("Who delivers zeppelin engines?", collection_ids=self.collection.ids)
        self.assertEqual(messages[-1]["citations"], [])
        self.assertNotIn("Hidden Vendor", conversation.message_ids[0].source_text)
        self.assertNotIn(str(hidden.id), json.dumps(conversation._provider_messages()))

    def test_search_knowledge_tool(self):
        self.index()
        self.provider.mock_reply = json.dumps([
            {"tool_calls": [{"name": "search_knowledge", "arguments": {"query": "free shipping orders"}}]},
            "Shipping is free above two hundred euros [1].",
        ])
        conversation, messages = self.ask("When is shipping free?")
        answer = conversation.message_ids[-1]
        call = answer.tool_call_ids
        self.assertEqual((call.tool_key, call.state, call.risk), ("search_knowledge", "done", "read"))
        self.assertIn("two hundred euros", call.result)
        self.assertEqual(messages[-1]["citations"][0]["title"], "Shipping")
        specs = {spec["name"]: spec for spec in self.env["ai.kit.toolbox"].with_user(self.user_ai)._get_tool_specs()}
        self.assertIn("Handbook (Company policies)", specs["search_knowledge"]["description"])

    def test_tool_is_offered_only_when_there_is_something_to_search(self):
        names = lambda: {spec["name"] for spec in self.env["ai.kit.toolbox"].with_user(self.user_ai)._get_tool_specs()}  # noqa: E731
        self.assertNotIn("search_knowledge", names(), "Nothing is indexed yet")
        self.index()
        self.assertIn("search_knowledge", names())
        self.collection.group_ids = self.env.ref("ai_kit_community.ai_kit_community_group_manager")
        self.assertNotIn("search_knowledge", names())

    # -- files ---------------------------------------------------------

    def attach(self, name, content, mimetype="text/plain", record=None):
        record = record or self.partner
        return self.env["ir.attachment"].create({
            "name": name, "raw": content, "mimetype": mimetype, "res_model": record._name, "res_id": record.id,
        })

    def test_chat_with_a_document(self):
        attachment = self.attach("contract.pdf", simple_pdf("The notice period is ninety days"), "application/pdf")
        conversation, _messages = self.ask("What is the notice period?", attachment_id=attachment.id)
        question = conversation.message_ids[0]
        self.assertEqual(question.attachment_id, attachment)
        self.assertEqual(question.context_label, "File: contract.pdf")
        self.assertIn("ninety days", conversation._provider_messages()[1]["content"])
        cache = self.env["ai.kit.file.text"].search([("attachment_id", "=", attachment.id)])
        self.assertIn("ninety days", cache.content)

    def test_long_document_sends_the_relevant_parts(self):
        filler = "\n\n".join(f"Clause {index}. " + "lorem ipsum dolor sit amet " * 40 for index in range(60))
        text = filler + "\n\nClause 99. The penalty for late delivery is four percent.\n\n" + filler
        attachment = self.attach("terms.txt", text.encode())
        conversation, _messages = self.ask("What is the penalty for late delivery?", attachment_id=attachment.id)
        question = conversation.message_ids[0]
        self.assertIn("most relevant parts", question.context_label)
        self.assertIn("four percent", question.context_text)
        self.assertLess(len(question.context_text), len(text) / 2)

    def test_recording_is_transcribed_once(self):
        attachment = self.attach("call.webm", b"sound", "audio/webm")
        self.provider.mock_reply = "The customer wants a quote for forty desks."
        media = self.env["ai.kit.media"].with_user(self.user_ai)
        self.assertEqual(media._attachment_text(attachment.with_user(self.user_ai)), "The customer wants a quote for forty desks.")
        media._attachment_text(attachment.with_user(self.user_ai))
        self.assertEqual(self.usage_count("transcription"), 1)

    def test_file_the_user_cannot_read(self):
        other_company = self.env["res.company"].create({"name": "Other Knowledge Company"})
        hidden = self.env["res.partner"].create({"name": "Hidden", "company_id": other_company.id})
        attachment = self.attach("secret.txt", b"Top secret margin: 80 percent", record=hidden)
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        with self.assertRaises(AccessError):
            conversation.send_message("What is the margin?", context={"attachment_id": attachment.id})

    def test_picture_goes_to_a_model_that_can_see(self):
        attachment = self.attach("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        with self.assertRaises(UserError):
            conversation.send_message("What is on the picture?", context={"attachment_id": attachment.id})
        self.model.supports_vision = True
        conversation.send_message("What is on the picture?", context={"attachment_id": attachment.id})
        turn = conversation._provider_messages(model=self.model)
        self.assertEqual(turn[-2]["files"][0]["mime"], "image/png")

    def test_picture_reaches_the_provider(self):
        self.cloud_model.supports_vision = True
        attachment = self.attach("photo.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")
        conversation = self.env["ai.kit.conversation"].with_user(self.user_ai).create({})
        body = {"choices": [{"message": {"content": "A chair."}, "finish_reason": "stop"}]}
        with patch(HTTP_REQUEST, return_value=FakeResponse(200, body)) as send:
            conversation.send_message("What is on the picture?", model_id=self.cloud_model.id, context={"attachment_id": attachment.id})
        content = send.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertEqual(content[1]["type"], "image_url")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_attachment_tools(self):
        attachment = self.attach("notes.txt", b"Deliver on Friday before noon.")
        self.provider.mock_reply = json.dumps([
            {"tool_calls": [{"name": "list_attachments", "arguments": {"model": "res.partner", "id": self.partner.id}}]},
            {"tool_calls": [{"name": "read_attachment", "arguments": {"attachment_id": attachment.id}}]},
            "Delivery is on Friday.",
        ])
        conversation, _messages = self.ask("When do we deliver?")
        listing, reading = conversation.message_ids[-1].tool_call_ids.sorted("round")
        self.assertIn('"notes.txt"', listing.result)
        self.assertIn("Deliver on Friday before noon.", reading.result)
        self.assertEqual(reading.state, "done")

    def test_attachment_tool_refuses_hidden_and_internal_files(self):
        other_company = self.env["res.company"].create({"name": "Other Knowledge Company"})
        hidden = self.env["res.partner"].create({"name": "Hidden", "company_id": other_company.id})
        secret = self.attach("secret.txt", b"Top secret", record=hidden)
        internal = self.attach("source.txt", b"Internal", record=self.returns)
        toolbox = self.env["ai.kit.toolbox"].with_user(self.user_ai)
        for attachment in (secret, internal):
            ok, outcome = toolbox._execute("read_attachment", {"attachment_id": attachment.id})
            self.assertFalse(ok)
            self.assertNotIn("secret", outcome["result"].lower().replace("top secret", "secret") if ok else "")
