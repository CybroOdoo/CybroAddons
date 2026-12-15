# -*- coding: utf-8 -*-
from odoo import fields, models


class WaCloudTemplateVariable(models.Model):
    _name = "wacloud.template.variable"
    _description = "WhatsApp Template Variable"
    _rec_name = "field_path"
    _order = "component, index"

    template_id = fields.Many2one("wacloud.template", required=True, ondelete="cascade")
    index = fields.Integer("Placeholder ({{n}})", required=True)
    component = fields.Selection([
        ("header", "Header"), ("body", "Body"), ("button", "Button"),
    ], default="body", required=True)
    source = fields.Selection([("field", "Field"), ("static", "Static")], default="field")
    field_path = fields.Char(help="e.g. partner_id.name")
    static_value = fields.Char()
    demo_value = fields.Char(help="Sample value shown to Meta at submission time")
