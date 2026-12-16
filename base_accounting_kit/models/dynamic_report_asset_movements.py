# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
"""Depreciation Summary: for a period, per asset model and asset,
the gross value at the start, additions, disposals and decreases, the value
at the end, the depreciation at the start, of the period, removed by
disposals and at the end, and the net value. Built from the asset's
acquisition value, its posted depreciation entries and its revaluation and
disposal entries (``account.move.source_asset_id``)."""
from datetime import timedelta

from odoo import _, fields, models

from .report_company import get_report_branches

# columns of the report (indexes)
VALUE_START, ADDITIONS, DECREASES, VALUE_END, DEP_START, DEP_PERIOD, DEP_REMOVED, DEP_END, NET = range(9)


class DynamicAssetMovements(models.AbstractModel):
    _name = 'account.dynamic.report.asset_movements'
    _inherit = 'account.dynamic.report'
    _description = 'Depreciation Summary'

    _filters = ('date',)

    def _report_title(self):
        return _("Depreciation Summary")

    def _option_defs(self):
        return [
            {'key': 'include_closed', 'label': _("Sold and Scrapped Assets"), 'type': 'bool',
             'default': True},
        ]

    def _columns(self, options):
        return [{'name': name, 'type': 'monetary'} for name in (
            _("Value at Start"), _("Additions"), _("Disposals & Decreases"), _("Value at End"),
            _("Depreciation at Start"), _("Depreciation"), _("Depreciation Removed"),
            _("Depreciation at End"), _("Net Value"))]

    def _assets(self, options):
        states = ['open', 'paused', 'close'] if options['include_closed'] else ['open', 'paused']
        return self.env['account.asset.asset'].search([
            ('type', '=', 'purchase'), ('state', 'in', states),
            ('company_id', 'in', get_report_branches(self.env.company).ids),
            ('date', '<=', fields.Date.to_string(options['date_to'])),
        ], order='category_id, date, id')

    @staticmethod
    def _asset_columns(asset, date_from, date_to):
        """The nine amounts of one asset for the period."""
        before = date_from - timedelta(days=1)
        changes = []  # (date, gross change, depreciation removed)
        for move in asset.disposal_move_ids.filtered(lambda m: m.state == 'posted'):
            gross = sum(move.line_ids.filtered(
                lambda l: l.account_id == asset.account_asset_id).mapped('balance'))
            removed = sum(move.line_ids.filtered(
                lambda l: l.account_id == asset.account_depreciation_id).mapped('debit'))
            changes.append((move.date, gross, removed))
        posted = [(line.move_id.date, line.amount) for line in asset.depreciation_line_ids
                  if line.move_id.state == 'posted']

        def gross_on(day):
            if asset.date > day:
                return 0.0
            return asset.acquisition_value + sum(g for d, g, _r in changes if d <= day)

        def depreciation_on(day):
            if asset.date > day:
                return 0.0
            return asset.imported_depreciation + sum(a for d, a in posted if d <= day) \
                - sum(r for d, _g, r in changes if d <= day)

        in_period = [(g, r) for d, g, r in changes if date_from <= d <= date_to]
        acquired = asset.acquisition_value if date_from <= asset.date <= date_to else 0.0
        columns = [0.0] * 9
        columns[VALUE_START] = gross_on(before)
        columns[ADDITIONS] = acquired + sum(g for g, _r in in_period if g > 0)
        columns[DECREASES] = -sum(g for g, _r in in_period if g < 0)
        columns[VALUE_END] = gross_on(date_to)
        columns[DEP_START] = depreciation_on(before)
        columns[DEP_PERIOD] = sum(a for d, a in posted if date_from <= d <= date_to) + (
            asset.imported_depreciation if date_from <= asset.date <= date_to else 0.0)
        columns[DEP_REMOVED] = sum(r for _g, r in in_period)
        columns[DEP_END] = depreciation_on(date_to)
        columns[NET] = columns[VALUE_END] - columns[DEP_END]
        return columns

    def _rows(self, options):
        """{asset model: [(asset, columns)]} without assets of no amount."""
        rows = {}
        for asset in self._assets(options):
            columns = self._asset_columns(asset, options['date_from'], options['date_to'])
            if any(abs(value) > 0.001 for value in columns):
                rows.setdefault(asset.category_id, []).append((asset, columns))
        return rows

    def _lines(self, options):
        lines, total = [], [0.0] * 9
        for model, assets in self._rows(options).items():
            sums = [sum(columns[i] for _asset, columns in assets) for i in range(9)]
            total = [a + b for a, b in zip(total, sums)]
            lines.append({'id': 'model_%s' % (model.id or 0), 'name': model.name or _("No asset model"),
                          'level': 0, 'columns': sums, 'unfoldable': True})
        lines.append({'id': 'total', 'name': _("Total"), 'level': 0, 'class': 'total', 'columns': total})
        return lines

    def _child_lines(self, options, line_id):
        if not line_id.startswith('model_'):
            return []
        model_id = int(line_id.split('_')[1])
        children = []
        for model, assets in self._rows(options).items():
            if (model.id or 0) != model_id:
                continue
            for asset, columns in assets:
                name = ' · '.join(filter(None, [asset.code, asset.name, fields.Date.to_string(asset.date),
                                                _("closed") if asset.state == 'close' else '']))
                children.append({'id': 'asset_%s' % asset.id, 'name': name, 'level': 1,
                                 'parent_id': line_id, 'columns': columns})
        return children

    def _line_action(self, options, line_id):
        if line_id.startswith('asset_'):
            asset = self.env['account.asset.asset'].browse(int(line_id.split('_')[1])).exists()
            return asset and {'type': 'ir.actions.act_window', 'res_model': 'account.asset.asset',
                              'res_id': asset.id, 'views': [(False, 'form')], 'target': 'current'}
        return False
