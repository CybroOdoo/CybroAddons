from odoo import models

from .studio_community_mixin import STUDIO_GROUP


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        info = super().session_info()
        info['studio_community_is_admin'] = self.env.user.has_group(STUDIO_GROUP)
        return info
