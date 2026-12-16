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
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AccountPaymentPromise(models.Model):
    """A customer's promise to pay an amount by a date, recorded
    from a call or by hand. Checked every day against the payments
    received since it was made: Kept when they reach the amount, Broken
    when the date passes without it (a task for the credit controller).
    The earliest open promise is the customer's "Will Pay By" date, which
    holds the reminders."""
    _name = 'account.payment.promise'
    _description = 'Payment Promise'
    _inherit = ['mail.thread']
    _order = 'date_promised desc, id desc'

    partner_id = fields.Many2one('res.partner', string="Customer", required=True, index=True,
                                 domain="[('parent_id', '=', False)]", tracking=True)
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary(string="Promised Amount", required=True, tracking=True)
    date_promised = fields.Date(string="Will Pay By", required=True, tracking=True)
    promised_on = fields.Date(string="Promised On", required=True, default=fields.Date.context_today)
    note = fields.Char(string="Note")
    user_id = fields.Many2one('res.users', string="Recorded By", default=lambda self: self.env.user)
    state = fields.Selection([('open', 'Open'), ('kept', 'Kept'), ('broken', 'Broken'),
                              ('cancelled', 'Cancelled')], string="Status", default='open',
                             required=True, tracking=True)
    received_amount = fields.Monetary(string="Received", readonly=True,
                                      help="Customer payments received since the promise was made.")
    closed_on = fields.Date(string="Closed On", readonly=True)

    @api.constrains('amount')
    def _check_amount(self):
        if any(promise.amount <= 0 for promise in self):
            raise ValidationError(_("A promised amount must be more than zero."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('partner_id'):
                vals['partner_id'] = self.env['res.partner'].browse(vals['partner_id']).commercial_partner_id.id
        promises = super().create(vals_list)
        promises._sync_will_pay_by()
        return promises

    def write(self, vals):
        res = super().write(vals)
        if {'state', 'date_promised', 'partner_id'} & set(vals):
            self._sync_will_pay_by()
        return res

    def _sync_will_pay_by(self):
        """The customer's "Will Pay By" (it holds the reminders) is the
        earliest open promise of that company."""
        for partner, company in {(p.partner_id, p.company_id) for p in self}:
            open_dates = self.search([('partner_id', '=', partner.id), ('company_id', '=', company.id),
                                      ('state', '=', 'open')]).mapped('date_promised')
            partner.sudo().with_company(company).payment_promise_date = min(open_dates) if open_dates else False

    @api.model
    def _customer_receipts(self, companies, date_from, date_to=None, partner=None):
        """Customer money received between two dates: receivable items paid
        through a bank, cash or card journal (payments with an entry,
        matched bank lines), plus customer payments registered without an
        entry (Odoo 20 books those when the bank line comes). Also used by
        the Collections Dashboard."""
        line_domain = [('company_id', 'in', companies.ids),
                       ('account_id.account_type', '=', 'asset_receivable'),
                       ('parent_state', '=', 'posted'), ('credit', '>', 0),
                       ('journal_id.type', 'in', ('bank', 'cash', 'credit')),
                       ('date', '>=', date_from)]
        payment_domain = [('company_id', 'in', companies.ids),
                          ('payment_type', '=', 'inbound'), ('partner_type', '=', 'customer'),
                          ('state', 'not in', ('draft', 'canceled', 'rejected')),
                          ('move_id', '=', False), ('date', '>=', date_from)]
        if date_to:
            line_domain.append(('date', '<=', date_to))
            payment_domain.append(('date', '<=', date_to))
        if partner:
            line_domain.append(('partner_id', 'child_of', partner.id))
            payment_domain.append(('partner_id', 'child_of', partner.id))
        lines = self.env['account.move.line'].sudo().search(line_domain)
        payments = self.env['account.payment'].sudo().search(payment_domain)
        return (sum(lines.mapped('credit')) + sum(payments.mapped('amount_company_currency_signed')),
                lines, payments)

    def _received(self):
        """Customer money received since the promise was made."""
        self.ensure_one()
        return self._customer_receipts(self.company_id, self.promised_on, partner=self.partner_id)[0]

    def _check_state(self):
        """Kept when the payments reach the amount, Broken when the date
        passed without it (task for the credit controller, chatter note)."""
        today = fields.Date.context_today(self)
        for promise in self.filtered(lambda p: p.state == 'open'):
            received = promise._received()
            values = {'received_amount': received}
            if promise.currency_id.compare_amounts(received, promise.amount) >= 0:
                values.update(state='kept', closed_on=today)
            elif promise.date_promised < today:
                values.update(state='broken', closed_on=today)
            promise.write(values)
            if values.get('state') == 'broken':
                partner = promise.partner_id.with_company(promise.company_id)
                partner.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=_("Broken promise: %s", partner.name),
                    note=_("%(partner)s promised %(amount)s by %(date)s; received %(received)s.",
                           partner=partner.name, amount=promise._format(promise.amount),
                           date=promise.date_promised, received=promise._format(received)),
                    user_id=(partner.collector_id or partner.user_id or promise.user_id or self.env.user).id)
                partner.message_post(body=_("Payment promise of %(amount)s by %(date)s broken.",
                                            amount=promise._format(promise.amount), date=promise.date_promised))

    def _format(self, amount):
        return self.currency_id.format(amount)

    def action_check_now(self):
        self._check_state()
        return True

    def action_cancel(self):
        self.write({'state': 'cancelled', 'closed_on': fields.Date.context_today(self)})
        return True

    @api.model
    def _cron_check_promises(self):
        """Daily: check the open promises of every company."""
        for company in self.sudo().search([('state', '=', 'open')]).company_id:
            self.sudo().with_company(company).search([
                ('state', '=', 'open'), ('company_id', '=', company.id)])._check_state()

    @api.model
    def _promises_from_will_pay_by(self):
        """Upgrade: a "Will Pay By" date set before promises existed becomes
        an open promise of the amount then due (once)."""
        Partner = self.env['res.partner'].sudo()
        for company in self.env['res.company'].sudo().search([]):
            partners = Partner.with_company(company).search([('payment_promise_date', '!=', False)])
            for partner in partners:
                if self.sudo().search_count([('partner_id', '=', partner.id), ('company_id', '=', company.id)]):
                    continue
                amount = partner.total_due
                if amount > 0:
                    self.sudo().with_company(company).create({
                        'partner_id': partner.id, 'company_id': company.id, 'amount': amount,
                        'date_promised': partner.payment_promise_date,
                        'note': _("From the Will Pay By date set before payment promises.")})
