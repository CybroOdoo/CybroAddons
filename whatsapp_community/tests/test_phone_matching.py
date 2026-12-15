# -*- coding: utf-8 -*-
from odoo.tests import tagged

from odoo.addons.whatsapp_community.tools.phone import normalize_number

from .common import WaCloudCommon


@tagged("post_install", "-at_install")
class TestPhoneMatching(WaCloudCommon):

    def test_normalize_number(self):
        """Numbers are converted to WhatsApp's international digits-only format."""
        cases = [
            ("+91 98765-43210", None, "919876543210"),
            ("0091 9876543210", None, "919876543210"),
            ("09876543210", self.india, "919876543210"),
            ("98765 43210", self.india, "919876543210"),
            ("919876543210", self.india, "919876543210"),
            ("", self.india, ""),
        ]
        for raw, country, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_number(raw, country), expected)

    def test_formatted_phone_matches_partner(self):
        """A partner stored as '+91 99887-76655' is found for sender 919988776655."""
        self.assertEqual(self.account._find_partner(self.number), self.partner)

    def test_other_company_partner_not_matched(self):
        """Partners restricted to another company are never matched."""
        other = self.env["res.partner"].create({
            "name": "B only", "phone": "+44 7700 900123", "company_id": self.company_b.id})
        self.assertFalse(self.account._find_partner("447700900123"))
        self.assertTrue(other)

    def test_inbound_from_unknown_number(self):
        """An unknown sender gets a partner (with an international phone), a
        conversation and a stored message; Meta's redelivery is deduplicated."""
        payload = {"entry": [{"changes": [{"field": "messages", "value": {
            "contacts": [{"wa_id": "447700900999", "profile": {"name": "New Person"}}],
            "messages": [{"from": "447700900999", "id": "wamid.in.1", "type": "text",
                          "text": {"body": "Hi!"}}],
        }}]}]}
        self.account._process_webhook(payload)
        self.account._process_webhook(payload)
        msgs = self.env["wacloud.message"].search([("wa_message_id", "=", "wamid.in.1")])
        self.assertEqual(len(msgs), 1)
        self.assertRecordValues(msgs, [{"direction": "inbound", "body": "Hi!", "state": "received"}])
        self.assertRecordValues(msgs.partner_id, [{"name": "New Person", "phone": "+447700900999"}])
        conv = self.env["wacloud.conversation"].search([("phone_number", "=", "447700900999")])
        self.assertTrue(conv.is_window_open)
        self.assertTrue(self.env["wacloud.conversation"]._is_window_open_for(self.account, "447700900999"))
