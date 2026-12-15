# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import WaCloudCommon


@tagged("post_install", "-at_install")
class TestWaCloudSecurity(WaCloudCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls._create_user("wa_plain_employee", [cls.env.ref("base.group_user")])
        cls.wa_user = cls._create_user("wa_operator", [cls.group_wa_user])
        cls.wa_user_b = cls._create_user("wa_operator_b", [cls.group_wa_user], cls.company_b)
        cls.conv = cls.env["wacloud.conversation"]._get_or_create(
            cls.account, cls.partner, cls.number)

    def test_channels_restricted_to_whatsapp_users(self):
        """Account and conversation channels are not open to all employees."""
        self.assertEqual(self.account.channel_id.group_public_id, self.group_wa_user)
        self.assertEqual(self.conv.channel_id.group_public_id, self.group_wa_user)

    def test_plain_employee_cannot_reply_to_customer(self):
        """An internal user without the WhatsApp group cannot post a reply
        (Discuss posts through sudo, so the check must not rely on env.su)."""
        with self.assertRaises(AccessError):
            self.conv.channel_id.with_user(self.employee).sudo().message_post(
                body="hi", message_type="comment")
        self.assertFalse(self._sent_messages())

    def test_other_company_operator_cannot_reply(self):
        """A WhatsApp user of another company cannot write to this account's customers."""
        with self.assertRaises(AccessError):
            self.conv.channel_id.with_user(self.wa_user_b).sudo().message_post(
                body="hi", message_type="comment")

    def test_operator_reply_is_sent(self):
        """An authorized operator's comment is forwarded to WhatsApp once."""
        self.conv.channel_id.with_user(self.wa_user).sudo().message_post(
            body=Markup("<p>Hello there</p>"), message_type="comment")
        sent = self._sent_messages()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["json"]["text"]["body"], "Hello there")

    def test_inbound_post_is_not_echoed(self):
        """Mirroring an inbound message (authored by the customer, or by the
        public user for unknown numbers) never sends it back."""
        self.conv.channel_id.message_post(body="from customer", message_type="comment",
                                          author_id=self.partner.id)
        public = self.env.ref("base.public_user")
        self.conv.channel_id.with_user(public).sudo().message_post(
            body="unknown number", message_type="comment")
        self.assertFalse(self._sent_messages())

    def test_bus_notification_limited_to_company(self):
        """Live UI notifications only reach WhatsApp users of the account's company."""
        targets = []
        self.patch(type(self.env["bus.bus"]), "_sendone",
                   lambda bus, target, ntype, payload: targets.append(target))
        msg = self.env["wacloud.message"]._send_outbound(
            self.account, self.partner, self.number, body="x", post_to_channel=False)
        self.assertTrue(msg)
        self.assertIn(self.wa_user, targets)
        self.assertNotIn(self.wa_user_b, targets)
        self.assertNotIn(self.employee, targets)

    def test_broadcast_isolated_per_company(self):
        """Company B's WhatsApp users cannot see company A's broadcasts and lists."""
        self.env["wacloud.broadcast"].create({"name": "A only", "account_id": self.account.id})
        self.env["wacloud.contact.list"].create({"name": "A list"})
        Broadcast = self.env["wacloud.broadcast"].with_user(self.wa_user_b)
        self.assertFalse(Broadcast.search([("name", "=", "A only")]))
        self.assertFalse(self.env["wacloud.contact.list"].with_user(self.wa_user_b).search(
            [("name", "=", "A list")]))
        self.assertTrue(self.env["wacloud.broadcast"].with_user(self.wa_user).search(
            [("name", "=", "A only")]))

    def test_secrets_encrypted_and_signature_checked(self):
        """Secrets are stored encrypted; webhook signatures are verified with the app secret."""
        import hashlib
        import hmac
        stored = self.account.sudo().access_token_encrypted
        self.assertTrue(stored)
        self.assertNotIn("test-token", stored)
        self.assertEqual(self.account._get_token(), "test-token")
        body = b'{"entry": []}'
        good = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
        self.assertTrue(self.account._verify_signature(body, good))
        self.assertFalse(self.account._verify_signature(body, "sha256=deadbeef"))
        self.assertFalse(self.account._verify_signature(body, ""))
