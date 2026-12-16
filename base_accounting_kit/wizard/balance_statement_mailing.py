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
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError
from odoo.tools.misc import formatLang


class BalanceStatementMailing(models.TransientModel):
    """Email Statement: the Balance Statement of one customer or vendor as
    a PDF (in the partner's language), opened in the mail composer with the
    statement template, so it can be edited and is logged in the chatter."""
    _name = 'balance.statement.mailing'
    _description = 'Email Statement'

    partner_id = fields.Many2one('res.partner', string="Partner", required=True, readonly=True)
    partner_type = fields.Selection([('customer', "Customer"), ('vendor', "Vendor")],
                                    string="Statement of", required=True, default='customer')
    date_from = fields.Date(string="From", required=True,
                            default=lambda self: self.env.company.compute_fiscalyear_dates(
                                fields.Date.context_today(self))['date_from'])
    date_to = fields.Date(string="To", required=True, default=fields.Date.context_today)
    statement_layout = fields.Selection(
        [('activity', "Balance brought forward"), ('unpaid', "Unpaid only")],
        string="Layout", required=True, default='activity')

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for mailing in self:
            if mailing.date_from > mailing.date_to:
                raise ValidationError(_("The start date is after the end date."))

    def _statement_options(self):
        self.ensure_one()
        return {
            'company_id': self.env.company.id,
            'date_preset': 'custom',
            'date_from': fields.Date.to_string(self.date_from),
            'date_to': fields.Date.to_string(self.date_to),
            'partner_ids': self.partner_id.commercial_partner_id.ids,
            'partner_type': self.partner_type,
            'statement_layout': self.statement_layout,
        }

    def _statement_pdf(self):
        """(file name, PDF bytes) of the statement, in the partner's language."""
        self.ensure_one()
        partner = self.partner_id.commercial_partner_id
        Statement = self.env['account.dynamic.report.balance_statement'].with_context(
            lang=partner.lang or self.env.lang)
        options = Statement._normalize_options(self._statement_options())
        report = self.env.ref('base_accounting_kit.action_report_kit_statement').with_context(
            lang=partner.lang or self.env.lang)
        pdf = report._render_qweb_pdf(report, data={
            'model': Statement._name, 'options': Statement._json(options)})[0]
        return '%s.pdf' % Statement._export_filename(options).replace('/', '-'), pdf

    def _statement_summary(self):
        """[(label, value)] shown in the email above the closing: period,
        balance at the end, overdue part and (customers) the bank accounts,
        from the same figures as the statement, in the partner's language."""
        self.ensure_one()
        partner = self.partner_id.commercial_partner_id
        Statement = self.env['account.dynamic.report.balance_statement'].with_context(
            lang=partner.lang or self.env.lang)
        options = Statement._normalize_options(dict(self._statement_options(), statement_layout='activity'))
        report = Statement._company_env(options)
        currency = report.env.company.currency_id
        balance = report._balances(options, [('date', '<=', self.date_to)]).get(partner.id, 0.0)
        day = report._ageing_day(options)
        open_items = report._items(dict(options, statement_layout='unpaid'), partner)
        overdue = report._sign(options) * sum(
            item.amount_residual for item in open_items if (item.date_maturity or item.date) < day)
        amount = lambda value: formatLang(report.env, value, currency_obj=currency)
        long_date = lambda value: report._long_date(report.env, value)
        rows = [
            (_("Statement period"), '%s – %s' % (long_date(self.date_from), long_date(self.date_to))),
            (_("Balance at %s", long_date(self.date_to)), amount(balance)),
        ]
        if currency.compare_amounts(overdue, 0.0) > 0:
            rows.append((_("Of which overdue"), amount(overdue)))
        if self.partner_type == 'customer':
            for index, bank in enumerate(report.env.company.partner_id.bank_ids):
                rows.append((_("Please pay to") if index == 0 else '', ' · '.join(filter(None, [
                    bank.bank_name, bank.account_number,
                    bank.bank_bic and _("BIC %s", bank.bank_bic)]))))
        return rows

    def action_open_composer(self):
        """The composer on the partner with the template's subject and body
        and the statement attached."""
        self.ensure_one()
        partner = self.partner_id.commercial_partner_id
        name, pdf = self._statement_pdf()
        attachment = self.env['ir.attachment'].create({
            'name': name, 'raw': pdf, 'mimetype': 'application/pdf',
            'res_model': 'mail.compose.message', 'res_id': 0,
        })
        template = self.env.ref('base_accounting_kit.mail_template_balance_statement',
                                raise_if_not_found=False)
        values = template.with_context(statement_summary=self._statement_summary())._generate_template(
            partner.ids, ('subject', 'body_html'))[partner.id] if template else {}
        recipient = self.env['res.partner'].browse(
            partner.address_get(['invoice'])['invoice']) if self.partner_type == 'customer' else partner
        return {
            'type': 'ir.actions.act_window',
            'name': _("Email Statement"),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_model': 'res.partner',
                'default_res_ids': partner.ids,
                'default_composition_mode': 'comment',
                'default_subject': values.get('subject') or name[:-4],
                'default_body': values.get('body_html') or '',
                'default_partner_ids': recipient.ids,
                'default_attachment_ids': attachment.ids,
                'default_subtype_xmlid': 'mail.mt_comment',
            },
        }
