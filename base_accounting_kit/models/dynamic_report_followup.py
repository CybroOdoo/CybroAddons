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
"""Follow-up Overview: the customers to follow up, as a dynamic report.

One line per customer with its open invoices and credit notes (the ones the
follow-up counts: ``res.partner._followup_invoice_domain``) and its
outstanding payments (``res.partner._followup_payment_domain``) spread over
the age buckets, the last follow-up level sent and the credit controller;
unfolding lists them. Always as of today: it shows what a
follow-up would send now."""
from odoo import _, fields, models

# (key, last day late of the bucket); None: no upper limit
AGE_BUCKETS = (
    ('not_due', 0), ('days_1_30', 30), ('days_31_60', 60), ('days_61_90', 90),
    ('days_over_90', None),
)


class DynamicFollowupOverview(models.AbstractModel):
    _name = 'account.dynamic.report.followup'
    _inherit = 'account.dynamic.report'
    _description = 'Follow-up Overview'

    _filters = ('partners',)
    _date_mode = 'single'

    def _report_title(self):
        return _("Follow-up Overview")

    def _option_defs(self):
        return [
            {'key': 'followup_scope', 'label': _("Customers"), 'type': 'select',
             'default': 'overdue',
             'values': {'overdue': _("With overdue invoices"),
                        'due': _("Reminder due"),
                        'open': _("With open invoices")}},
            {'key': 'collector_scope', 'label': _("Credit Controller"),
             'type': 'select', 'default': 'all',
             'values': {'all': _("Anyone"), 'mine': _("Me"),
                        'none': _("Not set")}},
            {'key': 'include_disputed', 'label': _("Disputed Invoices"),
             'type': 'bool', 'default': True},
        ]

    def _age_labels(self):
        return {'not_due': self.env._("Not Due"), 'days_1_30': self.env._("1-30"),
                'days_31_60': self.env._("31-60"), 'days_61_90': self.env._("61-90"),
                'days_over_90': self.env._("Over 90")}

    def _columns(self, options):
        labels = self._age_labels()
        return [{'name': labels[key], 'type': 'monetary'} for key, _limit in AGE_BUCKETS] + [
            {'name': _("Total"), 'type': 'monetary'},
            {'name': _("Last Follow-up Level"), 'type': 'text'},
            {'name': _("Credit Controller"), 'type': 'text'},
        ]

    @staticmethod
    def _bucket_index(days_late):
        for index, (_key, limit) in enumerate(AGE_BUCKETS):
            if limit is None or days_late <= limit:
                return index
        return len(AGE_BUCKETS) - 1

    def _documents(self, options):
        """{customer: account.move} of the open invoices and credit notes
        kept by the options, sorted by due date."""
        Partner = self.env['res.partner']
        domain = Partner._followup_invoice_domain()
        if options['partner_ids']:
            domain += [('commercial_partner_id', 'in', options['partner_ids'])]
        if not options['include_disputed']:
            domain += [('in_dispute', '=', False)]
        moves = self.env['account.move'].search(domain, order='invoice_date_due, id')
        customers = moves.commercial_partner_id
        if options['collector_scope'] == 'mine':
            customers = customers.filtered(lambda p: p.collector_id == self.env.user)
        elif options['collector_scope'] == 'none':
            customers = customers.filtered(lambda p: not p.collector_id)
        if options['followup_scope'] == 'overdue':
            customers = customers.filtered('overdue_invoice_ids')
        elif options['followup_scope'] == 'due':
            customers = customers.filtered(lambda p: p.followup_status == 'in_need_of_action')
        by_customer = {}
        for move in moves:
            if move.commercial_partner_id in customers:
                by_customer.setdefault(move.commercial_partner_id, self.env['account.move'])
                by_customer[move.commercial_partner_id] |= move
        return by_customer

    def _outstanding(self, customers):
        """{customer: account.move.line} of the outstanding payments of the
        customers shown (they reduce the amounts, never add a customer)."""
        return self.env['res.partner']._followup_outstanding_payments(customers)

    def _age_columns(self, due, amount, today):
        columns = [''] * len(AGE_BUCKETS)
        columns[self._bucket_index((today - due).days if due else 0)] = amount
        return columns + [amount]

    def _document_columns(self, move, today):
        return self._age_columns(move.invoice_date_due or move.invoice_date,
                                 move.amount_residual_signed, today)

    def _payment_columns(self, line, today):
        return self._age_columns(line.date_maturity or line.date,
                                 line.amount_residual, today)

    def _lines(self, options):
        today = fields.Date.context_today(self)
        lines, totals = [], [0.0] * (len(AGE_BUCKETS) + 1)
        documents = self._documents(options)
        payments = self._outstanding(self.env['res.partner'].union(documents.keys()))
        no_line = self.env['account.move.line']
        for customer in sorted(documents, key=lambda p: (p.name or '').lower()):
            amounts = [0.0] * (len(AGE_BUCKETS) + 1)
            rows = [self._document_columns(move, today) for move in documents[customer]]
            rows += [self._payment_columns(line, today)
                     for line in payments.get(customer.id, no_line)]
            for row in rows:
                amounts = [total + (value or 0.0) for total, value in zip(amounts, row)]
            totals = [total + value for total, value in zip(totals, amounts)]
            lines.append({
                'id': 'partner_%s' % customer.id, 'name': customer.name, 'level': 0,
                'columns': amounts + [customer.followup_level_id.name or '',
                                      customer.collector_id.name or ''],
                'unfoldable': True,
            })
        lines.append({'id': 'total', 'name': _("Total"), 'level': 0, 'class': 'total',
                      'columns': totals + ['', '']})
        return lines

    def _child_lines(self, options, line_id):
        if not line_id.startswith('partner_'):
            return []
        customer = self.env['res.partner'].browse(int(line_id.split('_')[1]))
        today = fields.Date.context_today(self)
        children = []
        for move in self._documents(dict(options, partner_ids=customer.ids)).get(customer, []):
            due = move.invoice_date_due or move.invoice_date
            late = (today - due).days if due else 0
            parts = [move.name, _("due %s", fields.Date.to_string(due)) if due else '']
            if late > 0:
                parts.append(_("%s days late", late))
            if move.move_type == 'out_refund':
                parts.append(_("credit note"))
            if move.in_dispute:
                parts.append(_("disputed"))
            children.append({
                'id': 'move_%s' % move.id, 'name': ' · '.join(filter(None, parts)),
                'level': 1, 'parent_id': line_id,
                'columns': self._document_columns(move, today) + [
                    move.reminder_step_id.name or '', ''],
            })
        if not children:
            return children
        for line in self._outstanding(customer).get(customer.id, []):
            parts = [line.move_id.name, _("dated %s", fields.Date.to_string(line.date)),
                     _("outstanding payment") if line.amount_residual < 0 else _("open entry")]
            children.append({
                'id': 'aml_%s' % line.id, 'name': ' · '.join(parts),
                'level': 1, 'parent_id': line_id,
                'columns': self._payment_columns(line, today) + ['', ''],
            })
        return children

    def _line_action(self, options, line_id):
        if line_id.startswith('aml_'):
            item = self.env['account.move.line'].browse(int(line_id.split('_')[1])).exists()
            if not item:
                return False
            line_id = 'move_%s' % item.move_id.id
        if line_id.startswith('move_'):
            move = self.env['account.move'].browse(int(line_id.split('_')[1])).exists()
            return move and {'type': 'ir.actions.act_window', 'res_model': 'account.move',
                             'res_id': move.id, 'views': [(False, 'form')], 'target': 'current'}
        if line_id.startswith('partner_'):
            customer = self.env['res.partner'].browse(int(line_id.split('_')[1])).exists()
            return customer and {
                'type': 'ir.actions.act_window', 'res_model': 'res.partner',
                'res_id': customer.id, 'target': 'current', 'name': customer.name,
                'views': [(self.env.ref('base_accounting_kit.res_partner_followup_view_form').id, 'form')],
            }
        return False
