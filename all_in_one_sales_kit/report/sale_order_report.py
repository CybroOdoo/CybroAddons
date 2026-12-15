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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#############################################################################
from odoo import api, models


class SaleOrderReport(models.AbstractModel):
    """It is to add new abstract model for sale_order_report."""
    _name = 'report.all_in_one_sales_kit.sale_order_report'
    _description = "Sale Order Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        """It is to pass report values."""
        self.env['sale.order'].check_access('read')
        self.env['sale.order.line'].check_access('read')
        data = dict(data or {})
        client_data = data.get('report_data') or {}
        report_data = {}
        active_id = (self.env.context.get('active_id')
                     or (docids and docids[0])
                     or data.get('record_id')
                     or client_data.get('id'))
        if not isinstance(active_id, int):
            active_id = None
        report_record = None
        if active_id:
            report_record = self.env['sales.report'].browse(active_id).exists()
        if not report_record and self.env.context.get('sale_order_report'):
            report_record = self.env['sales.report'].search(
                [('create_uid', '=', self.env.uid)], order='id desc', limit=1)
        if report_record:
            report_record.check_access('read')
            recomputed = report_record.sale_report(report_record.id)
            if recomputed:
                report_data = recomputed

        report_lines = report_data.get('report_lines', [])
        total_amount = sum(
            line.get('amount_total', 0) for line in report_lines
            if isinstance(line, dict)
        )
        data.update({
            'report_main_line_data': report_lines,
            'Filters': report_data.get('filters', {}),
            'company': self.env.company,
            'total_amount': total_amount,
        })
        return data
