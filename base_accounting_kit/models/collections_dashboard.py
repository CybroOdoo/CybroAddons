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
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import date_utils

from ..report.collection_analysis import AGING

DSO_DAYS = 90


class AccountCollectionsDashboard(models.AbstractModel):
    """Follow-up > Collections Dashboard: figures of the open
    customer invoices (Follow-up Aging rows), the payment promises, the
    money collected and the follow-ups sent, for the selected companies;
    every figure opens its list. Nothing is stored."""
    _name = 'account.collections.dashboard'
    _description = 'Collections Dashboard'

    def _check_rights(self):
        if not self.env.user.has_group('account.group_account_user'):
            raise AccessError(_("The Collections Dashboard is for accountants."))

    def _aging_domain(self):
        return [('company_id', 'in', self.env.companies.ids)]

    def _month_start(self):
        return date_utils.start_of(fields.Date.context_today(self), 'month')

    def _credit_sales(self, date_from, date_to):
        Move = self.env['account.move']
        total = Move._read_group([
            ('company_id', 'in', self.env.companies.ids), ('state', '=', 'posted'),
            ('move_type', 'in', ('out_invoice', 'out_refund')),
            ('invoice_date', '>=', date_from), ('invoice_date', '<=', date_to)],
            [], ['amount_total_signed:sum'])[0][0]
        return total or 0.0

    @api.model
    def get_dashboard(self):
        self._check_rights()
        today = fields.Date.context_today(self)
        currency = self.env.company.currency_id
        Aging = self.env['collection.analysis']
        domain = self._aging_domain()
        open_total = Aging._read_group(domain, [], ['amount_residual:sum'])[0][0] or 0.0
        overdue = Aging._read_group(domain + [('days_overdue', '>', 0)], [], ['amount_residual:sum'])[0][0] or 0.0
        disputed_count, disputed = Aging._read_group(domain + [('in_dispute', '=', True)], [],
                                                     ['__count', 'amount_residual:sum'])[0]
        sales = self._credit_sales(today - timedelta(days=DSO_DAYS - 1), today)
        Promise = self.env['account.payment.promise']
        promise_domain = [('company_id', 'in', self.env.companies.ids)]
        promises_week = Promise.search_count(promise_domain + [
            ('state', '=', 'open'), ('date_promised', '<=', today + timedelta(days=7))])
        broken = Promise.search_count(promise_domain + [
            ('state', '=', 'broken'), ('closed_on', '>=', today - timedelta(days=30))])
        collected = Promise._customer_receipts(self.env.companies, self._month_start(), today)[0]
        sent = self.env['account.followup.history'].search_count([
            ('company_id', 'in', self.env.companies.ids), ('date', '>=', self._month_start())])

        cards = [
            {'key': 'overdue', 'label': _("Overdue"), 'value': overdue, 'kind': 'money',
             'hint': _("Open invoices past their due date.")},
            {'key': 'overdue_rate', 'label': _("% Overdue"), 'kind': 'percent',
             'value': overdue * 100.0 / open_total if open_total else 0.0,
             'hint': _("Share of the open invoices that is overdue.")},
            {'key': 'dso', 'label': _("DSO"), 'kind': 'days',
             'value': open_total / sales * DSO_DAYS if sales else None,
             'hint': _("Days of sales still to collect (last %s days of sales).", DSO_DAYS)},
            {'key': 'disputed', 'label': _("In Dispute"), 'value': disputed or 0.0, 'kind': 'money',
             'count': disputed_count, 'hint': _("Invoices the customers contest.")},
            {'key': 'promises_week', 'label': _("Promises Due This Week"), 'value': promises_week,
             'kind': 'count', 'hint': _("Open payment promises due within 7 days.")},
            {'key': 'broken', 'label': _("Broken Promises"), 'value': broken, 'kind': 'count',
             'hint': _("Promises broken in the last 30 days.")},
            {'key': 'collected', 'label': _("Collected This Month"), 'value': collected, 'kind': 'money',
             'hint': _("Customer payments received since the 1st.")},
            {'key': 'sent', 'label': _("Follow-ups Sent This Month"), 'value': sent, 'kind': 'count',
             'hint': _("Reminders sent since the 1st.")},
        ]
        buckets = dict(((aging, (count, amount)) for aging, count, amount in Aging._read_group(
            domain, ['aging'], ['__count', 'amount_residual:sum'])))
        aging = [{'key': key, 'label': label, 'count': buckets.get(key, (0, 0.0))[0],
                  'amount': buckets.get(key, (0, 0.0))[1] or 0.0} for key, label in AGING]
        debtors = [{'partner_id': partner.id, 'name': partner.display_name, 'amount': amount,
                    'days': days, 'collector': partner.with_company(self.env.company).collector_id.name or ''}
                   for partner, amount, days in Aging._read_group(
                       domain + [('days_overdue', '>', 0)], ['partner_id'],
                       ['amount_residual:sum', 'days_overdue:max'], order='amount_residual:sum desc', limit=10)]
        open_promises = Promise.search(promise_domain + [('state', '=', 'open')])
        workload = []
        for collector, customers, amount in Aging._read_group(
                domain + [('days_overdue', '>', 0)], ['collector_id'],
                ['partner_id:count_distinct', 'amount_residual:sum'], order='amount_residual:sum desc'):
            promises = open_promises.filtered(
                lambda p, c=collector: p.partner_id.with_company(p.company_id).collector_id == c)
            workload.append({'collector_id': collector.id or 0,
                             'name': collector.name or _("No credit controller"),
                             'customers': customers, 'amount': amount, 'promises': len(promises)})
        return {'currency_id': currency.id, 'cards': cards, 'aging': aging,
                'debtors': debtors, 'workload': workload}

    @api.model
    def action_open(self, key, value=None):
        """List behind a figure of the dashboard."""
        self._check_rights()
        today = fields.Date.context_today(self)
        aging_action = {'type': 'ir.actions.act_window', 'res_model': 'collection.analysis',
                        'views': [(False, 'list'), (False, 'pivot')], 'target': 'current'}
        base = self._aging_domain()
        if key in ('overdue', 'overdue_rate', 'dso'):
            return dict(aging_action, name=_("Overdue Invoices"),
                        domain=base + ([('days_overdue', '>', 0)] if key != 'dso' else []))
        if key == 'disputed':
            return dict(aging_action, name=_("In Dispute"), domain=base + [('in_dispute', '=', True)])
        if key == 'aging':
            return dict(aging_action, name=dict(AGING).get(value, _("Open Invoices")),
                        domain=base + [('aging', '=', value)])
        if key == 'debtor':
            return dict(aging_action, name=_("Open Invoices"), domain=base + [('partner_id', '=', int(value))])
        if key == 'collector':
            return dict(aging_action, name=_("Overdue Invoices"),
                        domain=base + [('days_overdue', '>', 0), ('collector_id', '=', int(value) or False)])
        promise_action = {'type': 'ir.actions.act_window', 'res_model': 'account.payment.promise',
                          'views': [(False, 'list'), (False, 'form')], 'target': 'current'}
        companies = [('company_id', 'in', self.env.companies.ids)]
        if key == 'promises_week':
            return dict(promise_action, name=_("Promises Due This Week"), domain=companies + [
                ('state', '=', 'open'), ('date_promised', '<=', today + timedelta(days=7))])
        if key == 'broken':
            return dict(promise_action, name=_("Broken Promises"), domain=companies + [
                ('state', '=', 'broken'), ('closed_on', '>=', today - timedelta(days=30))])
        if key == 'collected':
            _total, lines, payments = self.env['account.payment.promise']._customer_receipts(
                self.env.companies, self._month_start(), today)
            if payments and not lines:
                return {'type': 'ir.actions.act_window', 'res_model': 'account.payment',
                        'name': _("Collected This Month"), 'views': [(False, 'list'), (False, 'form')],
                        'domain': [('id', 'in', payments.ids)]}
            return {'type': 'ir.actions.act_window', 'res_model': 'account.move.line',
                    'name': _("Collected This Month"), 'views': [(False, 'list')],
                    'domain': [('id', 'in', lines.ids)], 'context': {'group_by': 'partner_id'}}
        if key == 'sent':
            return {'type': 'ir.actions.act_window', 'res_model': 'account.followup.history',
                    'name': _("Follow-ups Sent This Month"), 'views': [(False, 'list')],
                    'domain': companies + [('date', '>=', self._month_start())]}
        raise UserError(_("Unknown figure: %s", key))
