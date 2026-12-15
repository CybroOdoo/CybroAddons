# -*- coding: utf-8 -*-
from odoo import models


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def action_wacloud_send(self):
        """Open the send wizard for the current record. Available on any
        chatter model, with no dependency on that model's own module."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send by WhatsApp"),
            "res_model": "wacloud.send.wizard",
            "views": [[False, "form"]],
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_partner_id": self._wacloud_partner().id,
            },
        }

    def _wacloud_partner(self):
        """Best-effort partner on the record (partner_id, or the record itself
        if it is a res.partner)."""
        self.ensure_one()
        if "partner_id" in self._fields and self.partner_id:
            return self.partner_id
        if self._name == "res.partner":
            return self
        return self.env["res.partner"]
