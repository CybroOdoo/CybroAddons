# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Vyshnav PP (odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
################################################################################
from odoo import api, models


class PosReport(models.AbstractModel):
    """ To retrieve the report days """
    _name = 'report.pos_report_generator.pos_order_report'
    _description = 'POS Report Generator'

    @api.model
    def _get_report_values(self, docids, data=None):
        """ This method is used to retrieve report values for a POS order
        report."""
        if self.env.context.get('pos_order_report'):
            if data.get('report_data'):
                data.update({'report_main_line_data': data.get('report_data')[
                    'report_lines'],
                        'Filters': data.get('report_data')['filters'],
                        'company': self.env.company,
                    })
            return data
