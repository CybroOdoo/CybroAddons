# -*- coding: utf-8 -*-
from odoo import fields, models


class WaCloudReminderLog(models.Model):
    _name = "wacloud.reminder.log"
    _description = "WhatsApp Reminder Sent Log"
    _rec_name = "sent_at"
    _order = "sent_at desc"

    company_id = fields.Many2one("res.company")
    rule_id = fields.Many2one("wacloud.reminder.rule", ondelete="cascade")
    res_id = fields.Integer("Invoice ID", index=True)
    partner_id = fields.Many2one("res.partner")
    message_id = fields.Many2one("wacloud.message")
    sent_at = fields.Datetime(default=fields.Datetime.now)
