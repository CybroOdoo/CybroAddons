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
"""PDC Maturity: the cheques not cleared yet, by cheque date.

Two sections, cheques received and cheques issued, each unfolding to its
cheques, with the amounts spread over Overdue (cheque date passed), the
next 7 days, the next 30 days and later. As of today."""
from odoo import _, fields, models

OPEN_STATES = ('received', 'deposited', 'issued')
# (key, last day ahead of the bucket); None: no upper limit
MATURITY_BUCKETS = (('overdue', -1), ('next_7', 7), ('next_30', 30), ('later', None))
DIRECTIONS = (('inbound', 'received'), ('outbound', 'issued'))


class DynamicChequeMaturity(models.AbstractModel):
    _name = 'account.dynamic.report.cheque_maturity'
    _inherit = 'account.dynamic.report'
    _description = 'PDC Maturity'

    _filters = ('journals', 'partners')
    _date_mode = 'single'

    def _report_title(self):
        return _("PDC Maturity")

    def _report_journal_domain(self, company):
        return super()._report_journal_domain(company) + [('type', '=', 'bank')]

    def _option_defs(self):
        return [
            {'key': 'cheque_direction', 'label': _("Cheques"), 'type': 'select',
             'default': 'both',
             'values': {'both': _("Received and issued"), 'inbound': _("Received"),
                        'outbound': _("Issued")}},
            {'key': 'pdc_only', 'label': _("Post-dated Only"), 'type': 'bool', 'default': False},
        ]

    def _bucket_labels(self):
        return {'overdue': self.env._("Overdue"), 'next_7': self.env._("Next 7 Days"),
                'next_30': self.env._("Next 30 Days"), 'later': self.env._("Later")}

    def _columns(self, options):
        labels = self._bucket_labels()
        return [{'name': labels[key], 'type': 'monetary'} for key, _limit in MATURITY_BUCKETS] + [
            {'name': _("Total"), 'type': 'monetary'},
            {'name': _("Status"), 'type': 'text'},
        ]

    @staticmethod
    def _bucket_index(days_ahead):
        for index, (_key, limit) in enumerate(MATURITY_BUCKETS):
            if limit is None or days_ahead <= limit:
                return index
        return len(MATURITY_BUCKETS) - 1

    def _cheques(self, options, payment_type):
        domain = [('is_cheque', '=', True), ('payment_type', '=', payment_type),
                  ('cheque_state', 'in', OPEN_STATES),
                  ('company_id', '=', options['company_id'])]
        if options['journal_ids']:
            domain.append(('journal_id', 'in', options['journal_ids']))
        if options['partner_ids']:
            domain.append(('partner_id.commercial_partner_id', 'in', options['partner_ids']))
        if options['pdc_only']:
            domain.append(('payment_method_line_id.code', '=', 'pdc'))
        payments = self.env['account.payment'].search(domain)
        return payments.sorted(lambda p: (p.effective_date or p.date, p.id))

    def _cheque_columns(self, payment, today):
        due = payment.effective_date or payment.date
        columns = [''] * len(MATURITY_BUCKETS)
        amount = abs(payment.amount_company_currency_signed)
        columns[self._bucket_index((due - today).days)] = amount
        return columns + [amount]

    def _directions(self, options):
        return [d for d in DIRECTIONS if options['cheque_direction'] in ('both', d[0])]

    def _lines(self, options):
        today = fields.Date.context_today(self)
        titles = {'inbound': _("Cheques Received"), 'outbound': _("Cheques Issued")}
        lines = []
        for payment_type, _state in self._directions(options):
            amounts = [0.0] * (len(MATURITY_BUCKETS) + 1)
            cheques = self._cheques(options, payment_type)
            for payment in cheques:
                amounts = [total + (value or 0.0) for total, value in
                           zip(amounts, self._cheque_columns(payment, today))]
            lines.append({
                'id': 'cheques_%s' % payment_type,
                'name': '%s (%s)' % (titles[payment_type], len(cheques)),
                'level': 0, 'columns': amounts + [''], 'unfoldable': bool(cheques),
            })
        return lines

    def _child_lines(self, options, line_id):
        if not line_id.startswith('cheques_'):
            return []
        payment_type = line_id.split('_', 1)[1]
        today = fields.Date.context_today(self)
        states = dict(self.env['account.payment']._fields['cheque_state'].selection)
        children = []
        for payment in self._cheques(options, payment_type):
            due = payment.effective_date or payment.date
            number = payment.cheque_reference or payment.check_number or payment.name
            parts = [fields.Date.to_string(due), payment.partner_id.name, number]
            late = (today - due).days
            if late > 0:
                parts.append(_("%s days past", late))
            children.append({
                'id': 'payment_%s' % payment.id, 'name': ' · '.join(filter(None, parts)),
                'level': 1, 'parent_id': line_id,
                'columns': self._cheque_columns(payment, today) + [states.get(payment.cheque_state, '')],
            })
        return children

    def _line_action(self, options, line_id):
        if line_id.startswith('payment_'):
            payment = self.env['account.payment'].browse(int(line_id.split('_')[1])).exists()
            return payment and {'type': 'ir.actions.act_window', 'res_model': 'account.payment',
                                'res_id': payment.id, 'views': [(False, 'form')], 'target': 'current'}
        if line_id.startswith('cheques_'):
            return self.env['ir.actions.actions']._for_xml_id(
                'base_accounting_kit.action_cheques_in_hand' if line_id.endswith('inbound')
                else 'base_accounting_kit.action_cheques_issued')
        return False
