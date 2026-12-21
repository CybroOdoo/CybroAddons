# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo import _, models


class FreightLeg(models.Model):
    _inherit = 'freight.leg'

    def action_set_stage(self, stage):
        if stage not in ('draft', 'quoting'):
            self.picking_id._freight_dg_check_approved(_("move the shipment on"))
        return super().action_set_stage(stage)

    def action_advance(self):
        self.picking_id._freight_dg_check_approved(_("move the shipment on"))
        return super().action_advance()
