# -*- coding: utf-8 -*-
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import WaCloudCommon


@tagged("post_install", "-at_install")
class TestAutomation(WaCloudCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rule = cls.env["wacloud.automation.rule"].create({
            "name": "SO confirmed", "account_id": cls.account.id,
            "trigger_type": "sale_order_confirm", "mode": "freeform",
            "body": "Order {{object.name}} confirmed for {{object.partner_id.name}}",
            "attach_document": False,
        })
        product = cls.env["product.product"].create({"name": "Widget", "list_price": 10})
        cls.order = cls.env["sale.order"].create({
            "partner_id": cls.partner.id,
            "order_line": [(0, 0, {"product_id": product.id, "product_uom_qty": 1})],
        })

    def _queued(self):
        return self.env["wacloud.message"].search(
            [("automation_rule_id", "=", self.rule.id)])

    def test_confirmation_queues_without_sending(self):
        """Confirming an order only queues the message: no Meta call happens
        inside the confirmation transaction; the queue cron delivers it."""
        self._open_window()
        self.order.action_confirm()
        msg = self._queued()
        self.assertRecordValues(msg, [{
            "state": "queued", "res_model": "sale.order", "res_id": self.order.id,
            "phone_number": self.number,
            "body": f"Order {self.order.name} confirmed for Asha Customer",
        }])
        self.assertFalse(self.api_calls)
        self.env["wacloud.message"]._cron_send_queued()
        self.assertEqual(msg.state, "sent")
        self.assertEqual(len(self._sent_messages()), 1)
        channel_bodies = msg.channel_id.message_ids.mapped("body")
        self.assertTrue(any(self.order.name in (b or "") for b in channel_bodies))

    def test_batch_confirmation_queues_one_per_order(self):
        """Confirming several orders at once queues one message per order."""
        self._open_window()
        order2 = self.order.copy()
        (self.order | order2).action_confirm()
        self.assertEqual(set(self._queued().mapped("res_id")), {self.order.id, order2.id})

    def test_freeform_skipped_when_window_closed(self):
        """A free-form rule is skipped (nothing queued) when the 24h window is closed."""
        self.order.action_confirm()
        self.assertFalse(self._queued())

    def test_template_rule_queues_even_when_window_closed(self):
        """Template rules are not bound by the 24h window."""
        self.rule.write({"mode": "template", "template_id": self._approved_template().id})
        self.order.action_confirm()
        self.assertEqual(self._queued().message_type, "template")

    @mute_logger("odoo.addons.whatsapp_community.models.wacloud_message")
    def test_broken_queued_message_does_not_block_queue(self):
        """A queued message whose preparation crashes is marked failed and the
        next ones are still delivered."""
        self._open_window()
        Msg = self.env["wacloud.message"]
        broken = Msg._prepare_outbound(self.account, self.partner, self.number,
                                       body="broken", record=self.order,
                                       automation_rule=self.rule)
        ok = Msg._prepare_outbound(self.account, self.partner, self.number, body="ok")
        self.rule.attach_document = True
        rule_cls = type(self.rule)

        def boom(rule, record):
            raise ValueError("report crashed")
        self.patch(rule_cls, "_get_pdf_attachment", boom)
        Msg._cron_send_queued()
        self.assertRecordValues(broken | ok, [{"state": "failed"}, {"state": "sent"}])
