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
from odoo import fields, models, tools
from odoo.tools import SQL

AGING = [
    ('not_due', "Not Due"),
    ('days_1_30', "1-30 Days"),
    ('days_31_60', "31-60 Days"),
    ('days_61_90', "61-90 Days"),
    ('days_over_90', "Over 90 Days"),
]


class CollectionAnalysis(models.Model):
    """Open customer invoices to collect, one row per invoice: how late,
    which step was sent, who follows the customer (read-only). The query
    runs on each read with the user's today (``_table_sql``), not the
    database's UTC date, so the days overdue follow the local date."""
    _name = 'collection.analysis'
    _description = 'Follow-up Aging'
    _auto = False
    _order = 'days_overdue desc, id'
    _rec_name = 'move_id'

    move_id = fields.Many2one('account.move', string="Invoice", readonly=True)
    partner_id = fields.Many2one('res.partner', string="Customer", readonly=True)
    company_id = fields.Many2one('res.company', string="Company", readonly=True)
    currency_id = fields.Many2one('res.currency', string="Currency", readonly=True)
    collector_id = fields.Many2one('res.users', string="Credit Controller", readonly=True)
    reminder_step_id = fields.Many2one('followup.line', string="Last Follow-up Level", readonly=True)
    invoice_date_due = fields.Date(string="Due Date", readonly=True)
    days_overdue = fields.Integer(string="Days Overdue", readonly=True, aggregator='max')
    aging = fields.Selection(AGING, string="Aging", readonly=True)
    amount_residual = fields.Monetary(string="Still to Pay", readonly=True,
                                      currency_field='currency_id')
    in_dispute = fields.Boolean(string="In Dispute", readonly=True)

    def init(self):
        # computed on each read since 8 Dec 2026: drop the old view
        tools.drop_view_if_exists(self.env.cr, self._table)

    @property
    def _table_sql(self):
        """The rows with the days overdue counted from the user's today."""
        self.env['account.move'].flush_model([
            'move_type', 'state', 'payment_state', 'commercial_partner_id', 'company_id',
            'reminder_step_id', 'invoice_date_due', 'invoice_date', 'amount_residual_signed',
            'in_dispute'])
        self.env['res.partner'].flush_model(['collector_id'])
        today = fields.Date.context_today(self)
        # the credit controller is company-dependent: a jsonb value per company
        return SQL("""(
            SELECT move.id AS id,
                   move.id AS move_id,
                   move.commercial_partner_id AS partner_id,
                   move.company_id AS company_id,
                   company.currency_id AS currency_id,
                   (partner.collector_id ->> move.company_id::text)::integer AS collector_id,
                   move.reminder_step_id AS reminder_step_id,
                   due.day AS invoice_date_due,
                   GREATEST(ref.today - due.day, 0) AS days_overdue,
                   CASE WHEN due.day >= ref.today THEN 'not_due'
                        WHEN ref.today - due.day <= 30 THEN 'days_1_30'
                        WHEN ref.today - due.day <= 60 THEN 'days_31_60'
                        WHEN ref.today - due.day <= 90 THEN 'days_61_90'
                        ELSE 'days_over_90' END AS aging,
                   move.amount_residual_signed AS amount_residual,
                   COALESCE(move.in_dispute, FALSE) AS in_dispute
              FROM account_move move
              JOIN res_company company ON company.id = move.company_id
              JOIN res_partner partner ON partner.id = move.commercial_partner_id
             CROSS JOIN (SELECT %s::date AS today) ref
             CROSS JOIN LATERAL (SELECT COALESCE(move.invoice_date_due, move.invoice_date) AS day) due
             WHERE move.move_type = 'out_invoice'
               AND move.state = 'posted'
               AND move.payment_state IN ('not_paid', 'partial')
        )""", today)

    def action_open_invoice(self):
        self.ensure_one()
        return self.move_id._get_records_action()
