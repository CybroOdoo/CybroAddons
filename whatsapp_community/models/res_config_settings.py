# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    wacloud_default_account_id = fields.Many2one(
        "wacloud.account", related="company_id.wacloud_default_account_id", readonly=False)
    wacloud_log_content = fields.Boolean(
        string="Download Inbound Media",
        config_parameter="wacloud.log_content", default=True,
        help="Download and store images, documents, audio and video customers "
             "send. Disable for stricter privacy: the message is still logged "
             "with its text/caption, without the file.")
