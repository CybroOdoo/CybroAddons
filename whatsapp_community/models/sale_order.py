# -*- coding: utf-8 -*-
from odoo import models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def action_confirm(self):
        res = super().action_confirm()
        # sudo: the confirming user only queues messages, rules are config
        self.env["wacloud.automation.rule"].sudo()._trigger_automated_message(
            "sale_order_confirm", self)
        return res
