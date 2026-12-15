# -*- coding: utf-8 -*-
import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import WaCloudCommon


@tagged("post_install", "-at_install")
class TestTemplates(WaCloudCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.template = cls.env["wacloud.template"].create({
            "name": "Vars", "template_name": "vars", "account_id": cls.account.id,
            "body_text": "Hi {{1}} {{2}} {{3}} {{4}}",
            "variable_ids": [
                (0, 0, {"index": 1, "source": "static", "static_value": "S", "demo_value": "S"}),
                (0, 0, {"index": 2, "source": "field", "field_path": "env.cr.dbname",
                        "static_value": "blocked", "demo_value": "x"}),
                (0, 0, {"index": 3, "source": "field", "field_path": "country_id",
                        "demo_value": "x"}),
                (0, 0, {"index": 4, "source": "field", "field_path": "country_id.code",
                        "demo_value": "x"}),
            ],
        })

    def _body_texts(self, record):
        comps = self.template._render_components(record)
        return [p["text"] for p in comps[0]["parameters"]]

    def test_field_paths_resolve_fields_only(self):
        """Variables follow real fields (relations shown by name) and never
        arbitrary attributes such as env."""
        self.assertEqual(self._body_texts(self.partner), ["S", "blocked", "India", "IN"])

    def test_outbound_body_stores_rendered_text(self):
        """A template message keeps the text the customer receives, with the
        placeholders filled in, so the chat history does not show {{n}}."""
        self.assertEqual(self.template._render_body_text(self.partner), "Hi S blocked India IN")
        msg = self.env["wacloud.message"]._send_outbound(
            self.account, self.partner, self.number, template=self._approved_template(),
            record=self.partner)
        self.assertEqual(msg.body, f"Hello {self.partner.name}")

    def test_object_prefix_in_field_path(self):
        """Paths written QWeb-style, "object.partner_id.name", resolve like
        "partner_id.name" (the form shown in the module screenshots)."""
        variable = self.template.variable_ids.filtered(lambda v: v.index == 4)
        variable.field_path = "object.country_id.code"
        self.assertEqual(self._body_texts(self.partner)[3], "IN")

    def test_static_values_sent_without_record(self):
        """Static values are sent even when no record is given (bots, broadcasts)."""
        self.assertEqual(self._body_texts(None), ["S", "blocked", "", ""])

    def test_media_header_requires_sample_and_app_id(self):
        """Submitting a media-header template needs a sample file and the Meta
        App ID; with both, the uploaded handle is used as example."""
        self.template.header_type = "document"
        with self.assertRaisesRegex(UserError, "Header Sample"):
            self.template.action_submit_to_meta()
        self.template.write({"header_sample": base64.b64encode(b"%PDF-1.4").decode(),
                             "header_sample_filename": "sample.pdf"})
        with self.assertRaisesRegex(UserError, "App ID"):
            self.template.action_submit_to_meta()
        self.account.app_id = "555"
        self.patch(type(self.account._get_client()), "upload_sample_media",
                   lambda api, app_id, data, mime, filename: "HANDLE-1")
        self.template.action_submit_to_meta()
        create_call = next(c for c in self.api_calls if c["path"].endswith("/message_templates"))
        header = create_call["json"]["components"][0]
        self.assertEqual(header["example"], {"header_handle": ["HANDLE-1"]})
        self.assertEqual(self.template.meta_status, "pending")

    def test_read_only_user_cannot_submit(self):
        """A WhatsApp user (read-only on templates) cannot push a template to
        Meta through RPC: refused before any API call."""
        user = self._create_user("wa_tpl_reader", [self.group_wa_user])
        self.template.variable_ids.demo_value = "x"
        with self.assertRaises(AccessError):
            self.template.with_user(user).action_submit_to_meta()
        self.assertFalse(self.api_calls)

    def test_missing_examples_rejected_before_api(self):
        """Placeholders without a demo value are reported before calling Meta."""
        tpl = self.env["wacloud.template"].create({
            "name": "No demo", "template_name": "no_demo", "account_id": self.account.id,
            "body_text": "Hi {{1}}"})
        with self.assertRaises(UserError):
            tpl.action_submit_to_meta()
        self.assertFalse(self.api_calls)

    def test_status_webhook_scoped_to_account(self):
        """A template status update only changes the template of the account
        that received the webhook, even if another account has the same name."""
        other = self.env["wacloud.account"].create({
            "name": "Other", "phone_number_id": "100002", "waba_id": "200002"})
        tpl_other = self.env["wacloud.template"].create({
            "name": "Vars", "template_name": "vars", "account_id": other.id, "body_text": "x"})
        other._process_webhook({"entry": [{"changes": [{
            "field": "message_template_status_update",
            "value": {"event": "APPROVED", "message_template_name": "vars",
                      "message_template_language": "en_US"},
        }]}]})
        self.assertEqual(tpl_other.meta_status, "approved")
        self.assertEqual(self.template.meta_status, "draft")

    def test_default_templates_seeded_per_account(self):
        """A new account gets one draft document template per installed app,
        with its variables ready for submission."""
        acc = self.env["wacloud.account"].create({
            "name": "Seeded", "phone_number_id": "100003", "waba_id": "200003"})
        tpls = self.env["wacloud.template"].search([("account_id", "=", acc.id)])
        self.assertEqual(sorted(tpls.mapped("model_name")),
                         ["account.move", "purchase.order", "sale.order", "stock.picking"])
        for tpl in tpls:
            self.assertEqual(tpl.header_type, "document")
            self.assertTrue(tpl.report_id)
            self.assertEqual(tpl.variable_ids.mapped("field_path"), ["partner_id.name", "name"])
