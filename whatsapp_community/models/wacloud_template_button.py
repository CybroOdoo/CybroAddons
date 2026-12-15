# -*- coding: utf-8 -*-
from odoo import fields, models


class WaCloudTemplateButton(models.Model):
    _name = "wacloud.template.button"
    _description = "WhatsApp Template Button"
    _rec_name = "text"
    _order = "sequence, id"

    template_id = fields.Many2one("wacloud.template", required=True, ondelete="cascade")
    button_type = fields.Selection([
        ("quick_reply", "Quick reply"), ("url", "URL"),
        ("phone_number", "Call"), ("copy_code", "Copy code"),
    ], required=True, default="quick_reply")
    text = fields.Char(required=True)
    url = fields.Char()
    phone_number = fields.Char()
    sequence = fields.Integer(default=10)
