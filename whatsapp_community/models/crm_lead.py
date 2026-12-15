# -*- coding: utf-8 -*-
from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    wacloud_account_id = fields.Many2one(
        "wacloud.account",
        string="WhatsApp Account",
        ondelete="set null",
        readonly=True,
        help="The WhatsApp account through which this lead was received.",
    )
    wacloud_conv_id = fields.Many2one(
        "wacloud.conversation",
        string="WhatsApp Conversation",
        ondelete="set null",
        readonly=True,
    )
