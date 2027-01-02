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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import models
from odoo.exceptions import AccessError


class IrActionsReport(models.Model):
    """Refuse the reports blocked by an access profile."""
    _inherit = 'ir.actions.report'

    def _access_studio_check_report(self, report_ref):
        rules = self.env['access.studio.profile']._get_rules()
        if not rules or not rules['reports']:
            return
        report = self._get_report(report_ref)
        if profile := rules['reports'].get(report.id):
            raise AccessError(self.env._(
                "The access profile \"%(profile)s\" does not let you print \"%(report)s\".",
                profile=profile, report=report.sudo().name))

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        self._access_studio_check_report(report_ref)
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)

    def _render_qweb_html(self, report_ref, docids, data=None):
        self._access_studio_check_report(report_ref)
        return super()._render_qweb_html(report_ref, docids, data=data)

    def _render_qweb_text(self, report_ref, docids, data=None):
        self._access_studio_check_report(report_ref)
        return super()._render_qweb_text(report_ref, docids, data=data)


class IrActionsServer(models.Model):
    """Refuse the server actions blocked by an access profile."""
    _inherit = 'ir.actions.server'

    def _can_execute_action_on_records(self, records):
        rules = self.env['access.studio.profile']._get_rules()
        if rules and (profile := rules['actions'].get(self.id)):
            raise AccessError(self.env._(
                "The access profile \"%(profile)s\" does not let you run \"%(action)s\".",
                profile=profile, action=self.sudo().name))
        return super()._can_execute_action_on_records(records)
