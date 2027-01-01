from odoo import fields, models


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    is_studio_view = fields.Boolean(
        string="Studio Customisation",
        copy=False,
        help="Extension view holding the changes made with Studio on its parent view.",
    )
