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
import io
from collections import defaultdict

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from .freight_access import GROUP_ACCOUNTS, require_group
from .stock_picking import FREIGHT_MODES, FREIGHT_STAGES

REPORT_TYPES = [
    ('shipments', "Shipment register"),
    ('customers', "Customers: revenue & margin"),
    ('carriers', "Carriers: loads & on-time"),
]


class FreightReportWizard(models.TransientModel):
    """Choose the period and filters of a freight report, then print or export it."""
    _name = 'freight.report.wizard'
    _description = "Freight Report"

    report_type = fields.Selection(REPORT_TYPES, string="Report", required=True, default='shipments')
    date_from = fields.Date(string="From", required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    date_to = fields.Date(string="To", required=True, default=fields.Date.context_today)
    status = fields.Selection([('all', "All shipments"), ('open', "Open only"), ('delivered', "Delivered only")],
                              string="Shipments", required=True, default='all')
    freight_mode = fields.Selection(FREIGHT_MODES, string="Mode")
    customer_ids = fields.Many2many('res.partner', 'freight_report_customer_rel', string="Customers")
    carrier_ids = fields.Many2many('res.partner', 'freight_report_carrier_rel', string="Carriers",
                                  domain=[('is_freight_carrier', '=', True)])

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from > wizard.date_to:
                raise UserError(_("The start date must be before the end date."))

    # ------------------------------------------------------------------
    # data
    # ------------------------------------------------------------------
    def _freight_report_shipments(self):
        """Shipments picked up (scheduled) in the period, with the filters applied."""
        self.ensure_one()
        Picking = self.env['stock.picking']
        lo = Picking._dash_utc(self.date_from)
        hi = Picking._dash_utc(fields.Date.add(self.date_to, days=1))
        domain = [('is_freight', '=', True), ('state', '!=', 'cancel'),
                  ('scheduled_date', '>=', lo), ('scheduled_date', '<', hi)]
        if self.status == 'open':
            domain.append(('freight_stage', '!=', 'delivered'))
        elif self.status == 'delivered':
            domain.append(('freight_stage', '=', 'delivered'))
        if self.freight_mode:
            domain.append(('freight_mode', '=', self.freight_mode))
        if self.customer_ids:
            domain.append(('owner_id', 'child_of', self.customer_ids.ids))
        if self.carrier_ids:
            domain.append(('freight_carrier_id', 'in', self.carrier_ids.ids))
        return Picking.search(domain, order='scheduled_date, id')

    def _freight_report_data(self):
        """{title, subtitle, filters, columns: [{label, kind}], rows: [[...]], totals: [...]}

        kind: text | date | int | float | money | pct
        """
        self.ensure_one()
        require_group(self.env, GROUP_ACCOUNTS, _("Freight reports show cost and margin: only Accounts can run them."))
        loads = self._freight_report_shipments()
        modes, stages = dict(FREIGHT_MODES), dict(FREIGHT_STAGES)
        title = dict(self._fields['report_type']._description_selection(self.env))[self.report_type]

        if self.report_type == 'shipments':
            columns = [(_("Shipment"), 'text'), (_("Pickup"), 'date'), (_("Customer"), 'text'), (_("Route"), 'text'),
                       (_("Mode"), 'text'), (_("Carrier"), 'text'), (_("Status"), 'text'), (_("Weight (kg)"), 'float'),
                       (_("Price"), 'money'), (_("Cost"), 'money'), (_("Margin"), 'money')]
            rows = [[s.name, s.scheduled_date and fields.Datetime.context_timestamp(self, s.scheduled_date).date(),
                     s.owner_id.commercial_partner_id.name or '', s.freight_route or '', modes.get(s.freight_mode, ''),
                     s.freight_carrier_id.name or '', stages.get(s.freight_stage, ''), s.freight_total_weight,
                     s.freight_price, s.freight_cost, s.freight_margin] for s in loads]
            totals = [_("Total (%s)", len(loads)), '', '', '', '', '', '', sum(loads.mapped('freight_total_weight')),
                      sum(loads.mapped('freight_price')), sum(loads.mapped('freight_cost')),
                      sum(loads.mapped('freight_margin'))]
        elif self.report_type == 'customers':
            columns = [(_("Customer"), 'text'), (_("Shipments"), 'int'), (_("Delivered"), 'int'),
                       (_("Weight (kg)"), 'float'), (_("Revenue"), 'money'), (_("Carrier cost"), 'money'),
                       (_("Margin"), 'money'), (_("Margin %"), 'pct')]
            groups = defaultdict(lambda: self.env['stock.picking'])
            for s in loads:
                groups[s.owner_id.commercial_partner_id] |= s
            rows = []
            for partner, group in sorted(groups.items(), key=lambda kv: -sum(kv[1].mapped('freight_price'))):
                price, cost = sum(group.mapped('freight_price')), sum(group.mapped('freight_cost'))
                rows.append([partner.name or _("No customer"), len(group),
                             len(group.filtered(lambda s: s.freight_stage == 'delivered')),
                             sum(group.mapped('freight_total_weight')), price, cost, price - cost,
                             (price - cost) / price if price else None])
            price, cost = sum(loads.mapped('freight_price')), sum(loads.mapped('freight_cost'))
            totals = [_("Total (%s)", len(rows)), len(loads),
                      len(loads.filtered(lambda s: s.freight_stage == 'delivered')),
                      sum(loads.mapped('freight_total_weight')), price, cost, price - cost,
                      (price - cost) / price if price else None]
        else:
            columns = [(_("Carrier"), 'text'), (_("Loads"), 'int'), (_("Delivered"), 'int'), (_("On time"), 'int'),
                       (_("On-time %"), 'pct'), (_("Late now"), 'int'), (_("Carrier cost"), 'money'),
                       (_("Avg cost / load"), 'money')]
            booked = loads.filtered('freight_carrier_id')
            groups = defaultdict(lambda: self.env['stock.picking'])
            for s in booked:
                groups[s.freight_carrier_id] |= s

            def stats(group):
                """Count, on-time share and totals of a group of shipments."""
                done = group.filtered(lambda s: s.freight_stage == 'delivered')
                timed = done.filtered(lambda s: s.freight_eta and s.date_done)
                on_time = len(timed.filtered(lambda s: s.date_done <= s.freight_eta))
                cost = sum(group.mapped('freight_cost'))
                return [len(group), len(done), on_time, on_time / len(timed) if timed else None,
                        len(group.filtered('freight_is_late')), cost, cost / len(group) if group else 0.0]

            rows = [[carrier.name] + stats(group)
                    for carrier, group in sorted(groups.items(), key=lambda kv: -len(kv[1]))]
            totals = [_("Total (%s)", len(rows))] + stats(booked)

        filters = []
        if self.status != 'all':
            filters.append(dict(self._fields['status']._description_selection(self.env))[self.status])
        if self.freight_mode:
            filters.append(modes[self.freight_mode])
        if self.customer_ids:
            filters.append(_("Customers: %s", ", ".join(self.customer_ids.mapped('name'))))
        if self.carrier_ids:
            filters.append(_("Carriers: %s", ", ".join(self.carrier_ids.mapped('name'))))
        return {
            'title': title,
            'subtitle': _("Pickups from %(start)s to %(end)s", start=format_date(self.env, self.date_from),
                          end=format_date(self.env, self.date_to)),
            'filters': filters,
            'columns': [{'label': label, 'kind': kind} for label, kind in columns],
            'rows': rows,
            'totals': totals,
            'currency': self.env.company.currency_id,
            'company': self.env.company,
        }

    # ------------------------------------------------------------------
    # output
    # ------------------------------------------------------------------
    def action_print_pdf(self):
        """Print the freight report as a PDF."""
        self.ensure_one()
        return self.env.ref('freight_management_system.action_report_freight_analysis').report_action(self)

    def action_export_xlsx(self):
        """Download the freight report as an Excel file."""
        self.ensure_one()
        data = self._freight_report_data()
        buffer = io.BytesIO()
        with xlsxwriter.Workbook(buffer, {'in_memory': True}) as book:
            sheet = book.add_worksheet(data['title'][:31])
            symbol = data['currency'].symbol or ''
            money_fmt = f'"{symbol}" #,##0.00' if data['currency'].position == 'before' else f'#,##0.00 "{symbol}"'
            numbers = {'text': None, 'date': 'yyyy-mm-dd', 'int': '#,##0', 'float': '#,##0.00',
                       'money': money_fmt, 'pct': '0.0%'}
            fmt = {'title': book.add_format({'bold': True, 'font_size': 15}),
                   'sub': book.add_format({'font_color': '#66666d'}),
                   'head': book.add_format({'bold': True, 'bg_color': '#f1f1ef', 'bottom': 1})}
            totals_fmt = {}
            for kind, num in numbers.items():
                fmt[kind] = book.add_format({'num_format': num} if num else {})
                totals_fmt[kind] = book.add_format(dict({'bold': True, 'top': 1}, **({'num_format': num} if num else {})))
            sheet.write(0, 0, data['title'], fmt['title'])
            sheet.write(1, 0, f"{data['company'].name} · {data['subtitle']}", fmt['sub'])
            if data['filters']:
                sheet.write(2, 0, " · ".join(data['filters']), fmt['sub'])
            top = 4
            kinds = [c['kind'] for c in data['columns']]
            for col, column in enumerate(data['columns']):
                sheet.write(top, col, column['label'], fmt['head'])
                sheet.set_column(col, col, 26 if column['kind'] == 'text' else 14)
            for r, row in enumerate(data['rows'], start=top + 1):
                for col, value in enumerate(row):
                    sheet.write(r, col, '' if value is None or value is False else value, fmt[kinds[col]])
            last = top + 1 + len(data['rows'])
            for col, value in enumerate(data['totals']):
                sheet.write(last, col, '' if value is None or value is False else value, totals_fmt[kinds[col]])
            sheet.freeze_panes(top + 1, 1)
            sheet.autofilter(top, 0, max(last - 1, top), len(kinds) - 1)
        name = f"{data['title']} {self.date_from}_{self.date_to}.xlsx".replace(':', '').replace('&', 'and')
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': buffer.getvalue(), 'res_model': self._name, 'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': f'/web/content/{attachment.id}?download=true', 'target': 'download'}
