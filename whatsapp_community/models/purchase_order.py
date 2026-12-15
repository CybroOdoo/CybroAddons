# -*- coding: utf-8 -*-
from odoo import models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def button_confirm(self):
        res = super().button_confirm()
        # sudo: the confirming user only queues messages, rules are config
        self.env["wacloud.automation.rule"].sudo()._trigger_automated_message(
            "purchase_confirm", self)
        return res
