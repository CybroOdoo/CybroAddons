# -*- coding: utf-8 -*-
from odoo import fields, models


class WaCloudBotMenuOption(models.Model):
    _name = "wacloud.bot.menu.option"
    _description = "WhatsApp Bot Menu Option"
    _rec_name = "title"
    _order = "sequence, id"

    menu_id = fields.Many2one("wacloud.bot.menu", required=True, ondelete="cascade")
    title = fields.Char(required=True)
    option_id = fields.Char("Payload ID", required=True)
    description = fields.Char(help="list menus only")
    next_action = fields.Selection([
        ("text", "Send text"), ("menu", "Open menu"),
        ("handoff", "Human handoff"), ("end", "End"),
    ], default="text", required=True)
    next_menu_id = fields.Many2one("wacloud.bot.menu")
    response_text = fields.Text()
    sequence = fields.Integer(default=10)
