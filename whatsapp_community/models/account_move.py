# -*- coding: utf-8 -*-
from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def action_post(self):
        res = super().action_post()
        # customer invoices only (credit notes are sale documents too).
        # sudo: the posting user only queues messages, rules are config
        self.env["wacloud.automation.rule"].sudo()._trigger_automated_message(
            "invoice_post", self.filtered(lambda m: m.move_type == "out_invoice"))
        return res
