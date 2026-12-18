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
from __future__ import annotations

from odoo import models, _
from odoo.exceptions import UserError


class HospitalSummaryReport(models.AbstractModel):
    """Report parser for the ``report_summary_document`` QWeb template.

    Odoo's report engine instantiates this AbstractModel (by its ``_name``,
    which follows the ``report.<module>.<template_xmlid>`` convention) and
    calls ``_get_report_values`` whenever
    ``medico_hospital_management.action_report_hospital_summary`` is rendered.

    A hospital report has no record behind it - only a report type and a
    set of filters - so nothing is printed from ``docids``: the drill-down
    arrives whole in ``data``, exactly as ``hospital.report.get_print_data``
    built it for the screen and for the .xlsx export. The payload is
    rebuilt here from that type and those filters rather than trusted as
    sent, so the printed numbers are the server's own and the manager/admin
    check runs again on the way in.
    """

    _name = 'report.medico_hospital_management.report_summary_document'
    _description = 'Hospital Summary Report Parser'

    def _get_report_values(self, docids: list[int], data: dict | None = None) -> dict:
        """Assemble the rendering context for the QWeb template."""
        data = data or {}
        report_type = data.get('report_type')
        if not report_type:
            raise UserError(_("No report filters found to render."))
        Report = self.env['hospital.report']
        values = Report.get_print_data(report_type, data.get('filters'))
        return {
            'doc_ids': [],
            'doc_model': 'hospital.report',
            'docs': self.env['hospital.report'],
            'format_cell': Report.format_cell,
            **values,
        }
