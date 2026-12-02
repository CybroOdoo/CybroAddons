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
from odoo import api, models


class PurchaseOrderImport(models.Model):
    """ A class that represents the already existing model purchase.order """
    _inherit = 'purchase.order'

    @api.model
    def get_import_templates(self):
        """Returns the xlsx import template file"""
        return [{
            'label': self.env._('Import Template for Purchase'),
            'template': '/import_template_download/static/xls/purchase_order_template.xlsx'
        }]
