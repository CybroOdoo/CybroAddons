# -*- coding: utf-8 -*-
from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        pending = self.filtered(lambda p: p.state != "done")
        res = super().button_validate()
        # customer deliveries only — not receipts or internal transfers.
        # sudo: the validating user only queues messages, rules are config
        self.env["wacloud.automation.rule"].sudo()._trigger_automated_message(
            "delivery_done",
            pending.filtered(lambda p: p.state == "done" and p.picking_type_code == "outgoing"))
        return res
