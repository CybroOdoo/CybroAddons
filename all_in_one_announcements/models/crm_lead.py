# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import api, models


class CrmLead(models.Model):
    """
       Model representing a CRM lead.
       This class extends the 'crm.lead' model and adds additional functionality
       specific to CRM leads.
       """
    _inherit = 'crm.lead'

    @api.model
    def get_pending_tasks(self, stage_id):
        """
            Retrieve the CRM lead based on a specific lead ID.
            :param stage_id: The ID of the CRM lead to open.
            :return: A dictionary representing an action to open the lead.
            """
        self.browse(int(stage_id)).check_access('read')
        return {
            'name': "CRM",
            'type': "ir.actions.act_window",
            'res_model': 'crm.lead',
            'domain': [('id', '=', stage_id)],
            'view_mode': "list,form",
            'views': [[False, "list"], [False, "form"]],
            'target': 'main',
        }
