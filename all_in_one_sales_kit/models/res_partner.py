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
from odoo import models


class ResPartner(models.Model):
    """res.partner is inherited."""
    _inherit = 'res.partner'

    def action_view_sale_order(self):
        """This is to add a new pivot view to customer to show
        their sale orders."""
        action = self.env['ir.actions.act_window']._for_xml_id(
            'sale.act_res_partner_2_sale_order')
        all_child = self.with_context(active_test=False).search(
            [('id', 'child_of', self.ids)])
        action["domain"] = [("partner_id", "in", all_child.ids)]
        action["view_mode"] = "list,kanban,form,graph,pivot"
        action["views"] = [(False, 'list'), (False, 'kanban'),
                           (False, 'form'), (False, 'graph'), (False, 'pivot')]
        return action
