# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.whatsapp_community.tools.cloud_api import WaCloudError

from .common import WaCloudCommon


@tagged("post_install", "-at_install")
class TestMessaging(WaCloudCommon):

    def _inbound(self, text, wamid):
        msg = {"from": self.number, "id": wamid, "type": "text", "text": {"body": text}}
        record = self.env["wacloud.message"]._store_inbound(self.account, self.partner, msg)
        return msg, record

    # -- delivery outcome / retries -----------------------------------------
    def test_failures_classified_for_retry(self):
        """Transient Meta errors are retryable; network timeouts and permanent
        errors are not (they could duplicate or will fail again)."""
        Msg = self.env["wacloud.message"]
        self.api_error = WaCloudError("timeout", code="network")
        network = Msg._send_outbound(self.account, self.partner, self.number, body="a")
        self.api_error = WaCloudError("window closed", code=131047)
        permanent = Msg._send_outbound(self.account, self.partner, self.number, body="b")
        self.api_error = WaCloudError("busy", code=None, retryable=True)
        transient = Msg._send_outbound(self.account, self.partner, self.number, body="c")
        self.assertRecordValues(network | permanent | transient, [
            {"state": "failed", "is_retryable": False},
            {"state": "failed", "is_retryable": False},
            {"state": "failed", "is_retryable": True},
        ])
        self.api_error = None
        self.api_calls.clear()
        Msg._cron_retry_failed()
        self.assertEqual(len(self._sent_messages()), 1)
        self.assertRecordValues(network | permanent | transient, [
            {"state": "failed", "retry_count": 0},
            {"state": "failed", "retry_count": 0},
            {"state": "sent", "retry_count": 1},
        ])

    def test_async_failure_status(self):
        """A 'failed' status webhook stores the error and its retryability."""
        msg = self.env["wacloud.message"]._send_outbound(
            self.account, self.partner, self.number, body="x")
        msg._apply_status({"status": "failed", "errors": [
            {"code": 131047, "title": "Re-engagement message",
             "error_data": {"details": "More than 24 hours have passed"}}]})
        self.assertRecordValues(msg, [{"state": "failed", "failure_type": "131047",
                                       "is_retryable": False,
                                       "failure_reason": "More than 24 hours have passed"}])

    def test_status_never_goes_backwards(self):
        """Out-of-order statuses ('read' before 'delivered') keep the furthest state."""
        msg = self.env["wacloud.message"]._send_outbound(
            self.account, self.partner, self.number, body="x")
        msg._apply_status({"status": "read"})
        msg._apply_status({"status": "delivered"})
        self.assertEqual(msg.state, "read")

    def test_inbound_uses_meta_timestamp(self):
        """Inbound messages are dated with Meta's event time, not the receive time."""
        msg = {"from": self.number, "id": "w-ts", "type": "text", "timestamp": "1767225600",
               "text": {"body": "hi"}}
        rec = self.env["wacloud.message"]._store_inbound(self.account, self.partner, msg)
        self.assertEqual(rec.timestamp, fields.Datetime.to_datetime("2026-01-01 00:00:00"))

    @mute_logger("odoo.addons.whatsapp_community.models.wacloud_account")
    def test_failing_webhook_event_is_isolated(self):
        """One event raising does not lose the other events of the delivery."""
        Account = type(self.account)
        original = Account._handle_inbound

        def flaky(account, msg, contacts):
            if msg["id"] == "bad":
                raise ValueError("boom")
            return original(account, msg, contacts)
        self.patch(Account, "_handle_inbound", flaky)
        self.account._process_webhook({"entry": [{"changes": [{"field": "messages", "value": {
            "messages": [
                {"from": self.number, "id": "bad", "type": "text", "text": {"body": "1"}},
                {"from": self.number, "id": "good", "type": "text", "text": {"body": "2"}},
            ]}}]}]})
        self.assertTrue(self.env["wacloud.message"].search([("wa_message_id", "=", "good")]))

    # -- chatbot ----------------------------------------------------------------
    def test_bot_handoff_resets_after_timeout(self):
        """A handed-off session goes back to the bot once the customer was
        silent longer than the timeout, but stays with the operator otherwise."""
        bot = self.env["wacloud.bot"].create({"name": "Bot", "handoff_timeout_hours": 2})
        session = self.env["wacloud.bot.session"].create({
            "account_id": self.account.id, "bot_id": bot.id, "phone_number": self.number,
            "state": "handed_off",
            "last_interaction_at": fields.Datetime.now() - timedelta(hours=3)})
        bot._process_inbound(self.account, self.partner, *self._inbound("hello", "w1"))
        self.assertEqual(session.state, "active")
        session.state = "handed_off"
        bot._process_inbound(self.account, self.partner, *self._inbound("again", "w2"))
        self.assertEqual(session.state, "handed_off")

    def test_bot_menu_stored_in_history(self):
        """An interactive menu is stored as an outbound message (visible to
        operators) and resent with its buttons."""
        bot = self.env["wacloud.bot"].create({"name": "Bot"})
        menu = self.env["wacloud.bot.menu"].create({
            "name": "Main", "bot_id": bot.id, "body": "How can we help?",
            "option_ids": [(0, 0, {"title": "Orders", "option_id": "orders"}),
                           (0, 0, {"title": "Support", "option_id": "support"})]})
        self.env["wacloud.bot.rule"].create({
            "bot_id": bot.id, "name": "menu", "keywords": "menu",
            "response_type": "menu", "menu_id": menu.id})
        bot._process_inbound(self.account, self.partner, *self._inbound("menu", "w3"))
        out = self.env["wacloud.message"].search(
            [("direction", "=", "outbound"), ("message_type", "=", "interactive")])
        self.assertEqual(len(out), 1)
        self.assertIn("• Orders", out.body)
        self.assertEqual(out.interactive_payload["type"], "button")
        session = self.env["wacloud.bot.session"].search([("phone_number", "=", self.number)])
        self.assertEqual(session.current_menu_id, menu)
        out.state = "failed"
        self.api_calls.clear()
        out.action_resend()
        self.assertEqual(self._sent_messages()[0]["json"]["type"], "interactive")

    # -- broadcast --------------------------------------------------------------
    def test_broadcast_send_only_queues(self):
        """Clicking Send creates the recipient logs and triggers the cron, but
        sends nothing inside the request."""
        b = self.env["wacloud.broadcast"].create({
            "name": "B", "account_id": self.account.id, "body": "x",
            "partner_ids": [(6, 0, self.partner.ids)]})
        b.action_send()
        self.assertEqual(b.state, "running")
        self.assertRecordValues(b.log_ids, [{"state": "pending", "phone_number": self.number}])
        self.assertFalse(self.api_calls)
        self.assertEqual(b.company_id, self.account.company_id)

    def test_broadcast_freeform_respects_window(self):
        """Free-form broadcasts skip contacts whose 24h window is closed
        without calling Meta, and send to those with an open window."""
        closed = self.env["res.partner"].create({"name": "Closed", "phone": "+91 91234 56789"})
        self._open_window()
        b = self.env["wacloud.broadcast"].create({
            "name": "B", "account_id": self.account.id, "body": "hello",
            "partner_ids": [(6, 0, (self.partner | closed).ids)]})
        b.action_send()
        b._process_batch()
        logs = b.log_ids.sorted(lambda l: l.partner_id.name)
        self.assertRecordValues(logs, [{"state": "sent"}, {"state": "failed"}])
        self.assertIn("24h window", logs[1].failure_reason)
        self.assertEqual(len(self._sent_messages()), 1)
        self.assertEqual(b.state, "done")

    def test_broadcast_template_uses_partner_variables(self):
        """Template broadcasts resolve variables on each recipient."""
        tpl = self._approved_template()
        b = self.env["wacloud.broadcast"].create({
            "name": "B", "account_id": self.account.id, "mode": "template",
            "template_id": tpl.id, "partner_ids": [(6, 0, self.partner.ids)]})
        b.action_send()
        b._process_batch()
        payload = self._sent_messages()[0]["json"]["template"]
        self.assertEqual(payload["components"][0]["parameters"][0]["text"], "Asha Customer")

    # -- send wizard --------------------------------------------------------------
    def test_wizard_number_and_window(self):
        """The wizard proposes the normalized number and requires a template
        when the window is closed."""
        wizard = self.env["wacloud.send.wizard"].create({
            "account_id": self.account.id, "partner_id": self.partner.id,
            "res_model": "res.partner", "res_id": self.partner.id})
        self.assertEqual(wizard.number, self.number)
        self.assertEqual(wizard.mode, "template")
        with self.assertRaises(UserError):
            wizard.action_send()
