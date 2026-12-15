# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    wacloud_default_account_id = fields.Many2one(
        "wacloud.account", string="Default WhatsApp Account",
        domain="[('company_id', '=', id)]")
