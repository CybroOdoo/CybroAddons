# -*- coding: utf-8 -*-
from odoo import fields, models


class WaCloudBroadcastLog(models.Model):
    _name = "wacloud.broadcast.log"
    _description = "WhatsApp Broadcast Recipient Log"
    _rec_name = "phone_number"
    _order = "id asc"

    broadcast_id = fields.Many2one(
        "wacloud.broadcast", required=True,
        ondelete="cascade", index=True,
    )
    partner_id = fields.Many2one("res.partner", index=True, readonly=True)
    phone_number = fields.Char(readonly=True)
    message_id = fields.Many2one("wacloud.message", readonly=True)
    state = fields.Selection([
        ("pending",   "Pending"),
        ("sent",      "Sent"),
        ("failed",    "Failed"),
        ("cancelled", "Cancelled"),
    ], default="pending")
    failure_reason = fields.Char(readonly=True)
