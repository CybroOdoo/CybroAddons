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

from odoo import Command
from dateutil.relativedelta import relativedelta

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tools import date_utils

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestCollectorWorkflow(AccountingKitTestCommon):
    """Follow-up History (each send, settled once paid), Payment
    Promises (Will Pay By kept in step, Kept / Broken with a task, kept
    rate), Record Call (promise, dispute, call back), payment behaviour
    (average days late, paid on time, "Usually Pays Late" filter)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        plan = cls.env['account.followup'].search([('company_id', '=', cls.company.id)], limit=1) \
            or cls.env['account.followup'].create({'company_id': cls.company.id})
        plan.followup_line_ids.unlink()
        plan.is_default_plan = True
        cls.level1 = cls.env['followup.line'].create(
            {'name': 'Kit G1', 'delay': 10, 'followup_id': plan.id, 'send_email': False})
        cls.customer = cls.env['res.partner'].create({'name': 'Kit G Customer', 'is_company': True})
        cls.Promise = cls.env['account.payment.promise']

    def invoice(self, partner, amount, due_days):
        due = self.today - timedelta(days=due_days)
        move = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partner.id,
            'invoice_date': self.today - timedelta(days=max(due_days, 0) + 1),
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        move.invoice_date_due = due
        return move

    def pay(self, move, amount=None, day=None):
        values = {'payment_date': day or self.today}
        if amount:
            values['amount'] = amount
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create(values).action_create_payments()

    def test_followup_history(self):
        """A follow-up sent leaves a history line (level, channel, overdue
        amount, invoices); it is settled once its invoices are paid."""
        move = self.invoice(self.customer, 400, 15)
        self.customer._send_followup()
        history = self.customer.followup_history_ids
        self.assertEqual(len(history), 1)
        self.assertEqual((history.level_id, history.channel), (self.level1, 'logged'))
        self.assertAlmostEqual(history.overdue_amount, 400)
        self.assertEqual(history.move_ids, move)
        self.assertFalse(history.settled)
        self.pay(move)
        self.assertTrue(history.settled)

    def test_promises(self):
        """A promise sets Will Pay By; payments reaching the amount make it
        Kept; a passed date without them makes it Broken with a task;
        kept rate."""
        move = self.invoice(self.customer, 500, 20)
        promise = self.Promise.create({'partner_id': self.customer.id, 'amount': 500,
                                       'date_promised': self.today + timedelta(days=5)})
        self.assertEqual(self.customer.payment_promise_date, self.today + timedelta(days=5))
        self.assertEqual(self.customer.followup_status, 'with_overdue_invoices')
        self.pay(move)
        promise.action_check_now()
        self.assertEqual(promise.state, 'kept')
        self.assertAlmostEqual(promise.received_amount, 500)
        self.assertFalse(self.customer.payment_promise_date)

        # another customer: promised 300 by yesterday, paid 100 only
        slow = self.env['res.partner'].create({'name': 'Kit G Slow', 'is_company': True})
        move = self.invoice(slow, 300, 20)
        late = self.Promise.create({'partner_id': slow.id, 'amount': 300,
                                    'promised_on': self.today - timedelta(days=10),
                                    'date_promised': self.today - timedelta(days=1)})
        self.pay(move, amount=100)
        activities = slow.activity_ids
        self.Promise._cron_check_promises()
        self.assertEqual(late.state, 'broken')
        self.assertAlmostEqual(late.received_amount, 100)
        self.assertTrue(slow.activity_ids - activities)
        self.assertEqual(self.customer.promise_kept_rate, '1 of 1 kept')
        self.Promise.create({'partner_id': self.customer.id, 'amount': 50, 'state': 'broken',
                             'date_promised': self.today - timedelta(days=30)})
        self.customer.invalidate_recordset(['promise_kept_rate'])
        self.assertEqual(self.customer.promise_kept_rate, '1 of 2 kept')
        with self.assertRaises(Exception):
            self.Promise.create({'partner_id': self.customer.id, 'amount': 0,
                                 'date_promised': self.today})

    def test_record_call(self):
        """Call outcomes: a promise, invoices in dispute, a call-back task;
        each leaves a chatter note."""
        move = self.invoice(self.customer, 250, 15)
        Outcome = self.env['followup.call.outcome']
        action = self.customer.action_record_call()
        self.assertEqual(action['res_model'], 'followup.call.outcome')
        wizard = Outcome.create({'partner_id': self.customer.id, 'outcome': 'promise',
                                 'promise_amount': 250, 'promise_date': self.today + timedelta(days=3),
                                 'note': 'Paying Friday'})
        wizard.action_confirm()
        self.assertEqual(self.customer.payment_promise_ids.amount, 250)
        self.assertIn('Promised to Pay', self.customer.message_ids[0].body)
        Outcome.create({'partner_id': self.customer.id, 'outcome': 'dispute',
                        'dispute_move_ids': [Command.set(move.ids)], 'dispute_reason': 'Wrong qty'}).action_confirm()
        self.assertTrue(move.in_dispute)
        self.assertEqual(move.dispute_note, 'Wrong qty')
        before = self.customer.activity_ids
        Outcome.create({'partner_id': self.customer.id, 'outcome': 'call_back',
                        'call_back_date': self.today + timedelta(days=2)}).action_confirm()
        new = self.customer.activity_ids - before
        self.assertEqual(new.activity_type_id, self.env.ref('mail.mail_activity_data_call'))
        with self.assertRaises(UserError):
            Outcome.create({'partner_id': self.customer.id, 'outcome': 'call_back'}).action_confirm()

    def test_payment_behaviour(self):
        """Three invoices paid 10 days late: average 10 days late, 0% on
        time, usually pays late (found by the filter); a customer paying on
        time is not."""
        for _index in range(3):
            self.pay(self.invoice(self.customer, 100, 10))
        punctual = self.env['res.partner'].create({'name': 'Kit G Punctual', 'is_company': True})
        for _index in range(3):
            self.pay(self.invoice(punctual, 100, -5))
        self.env.invalidate_all()
        self.assertAlmostEqual(self.customer.paid_avg_days_late, 10)
        self.assertEqual(self.customer.paid_on_time_rate, 0)
        self.assertEqual(self.customer.last_payment_date, self.today)
        self.assertTrue(self.customer.pays_late)
        self.assertEqual(punctual.paid_on_time_rate, 100)
        self.assertFalse(punctual.pays_late)
        late = self.env['res.partner'].search([('pays_late', '=', True)])
        self.assertIn(self.customer, late)
        self.assertNotIn(punctual, late)

    def test_will_pay_by_upgrade(self):
        """Upgrade: a Will Pay By date set before becomes an open promise of
        the amount due, once."""
        self.invoice(self.customer, 700, 5)
        self.customer.payment_promise_date = self.today + timedelta(days=4)
        self.Promise._promises_from_will_pay_by()
        self.Promise._promises_from_will_pay_by()
        promise = self.customer.payment_promise_ids
        self.assertEqual(len(promise), 1)
        self.assertEqual((promise.amount, promise.state), (700, 'open'))
        self.assertEqual(promise.date_promised, self.today + timedelta(days=4))

    def test_collections_dashboard(self):
        """Figures of the dashboard and the lists they open: overdue, % and
        DSO, disputes, promises due / broken, collected and sent this
        month, overdue by age, top debtors, workload; accountants only."""
        Dashboard = self.env['account.collections.dashboard']
        before = {c['key']: c['value'] for c in Dashboard.get_dashboard()['cards']}
        controller = new_test_user(self.env, login='kit_h_ctrl', groups='account.group_account_user,base.group_user')
        self.customer.collector_id = controller
        late = self.invoice(self.customer, 1000, 40)
        self.invoice(self.customer, 500, -10)
        disputed = self.invoice(self.customer, 200, 5)
        disputed.in_dispute = True
        self.customer._send_followup()  # before the promise, which holds the reminders
        self.Promise.create({'partner_id': self.customer.id, 'amount': 100,
                             'date_promised': self.today + timedelta(days=3)})
        paid = self.invoice(self.customer, 300, 2)
        self.pay(paid)
        data = Dashboard.get_dashboard()
        cards = {c['key']: c for c in data['cards']}
        self.assertAlmostEqual(cards['overdue']['value'] - before['overdue'], 1200)
        self.assertAlmostEqual(cards['disputed']['value'] - before['disputed'], 200)
        self.assertEqual(cards['promises_week']['value'] - before['promises_week'], 1)
        self.assertAlmostEqual(cards['collected']['value'] - before['collected'], 300)
        self.assertEqual(cards['sent']['value'] - before['sent'], 1)
        self.assertTrue(0 < cards['overdue_rate']['value'] <= 100)
        self.assertTrue(cards['dso']['value'])
        buckets = {b['key']: b for b in data['aging']}
        self.assertEqual(list(buckets), ['not_due', 'days_1_30', 'days_31_60', 'days_61_90', 'days_over_90'])
        self.assertIn(self.customer.id, [d['partner_id'] for d in data['debtors']])
        row = next(w for w in data['workload'] if w['collector_id'] == controller.id)
        self.assertEqual((row['customers'], row['promises']), (1, 1))
        overdue = Dashboard.action_open('overdue')
        self.assertIn(late, self.env['collection.analysis'].search(overdue['domain']).move_id)
        aging = Dashboard.action_open('aging', 'days_31_60')
        self.assertEqual(self.env['collection.analysis'].search(aging['domain'] + [
            ('partner_id', '=', self.customer.id)]).move_id, late)
        self.assertEqual(self.env['account.payment.promise'].search(
            Dashboard.action_open('promises_week')['domain']).partner_id, self.customer)
        self.assertEqual(Dashboard.action_open('collector', controller.id)['res_model'], 'collection.analysis')
        reader = new_test_user(self.env, login='kit_h_ro', groups='account.group_account_readonly,base.group_user')
        with self.assertRaises(AccessError):
            Dashboard.with_user(reader).get_dashboard()

    def test_receivables_kpis(self):
        """Receivables KPIs: one column per month; last month's receivables
        and overdue at month end, credit sales, collected and days late."""
        report = self.env['account.dynamic.report.receivables_kpi']
        last_month_end = date_utils.start_of(self.today, 'month') - timedelta(days=1)
        first = date_utils.start_of(last_month_end, 'month')
        options = {'date_preset': 'custom', 'date_to': str(last_month_end), 'period_count': 3}
        before = {line['id']: line['columns'] for line in report.get_report(options)['lines']}
        move = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'invoice_date': first,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 800,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        move.invoice_date_due = first + timedelta(days=5)
        paid = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.customer.id, 'invoice_date': first,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 200,
                                                 'tax_ids': [Command.clear()]})]})
        paid.action_post()
        paid.invoice_date_due = first + timedelta(days=2)
        self.pay(paid, day=first + timedelta(days=9))
        result = report.get_report(options)
        self.assertEqual(len(result['columns']), 3)
        lines = {line['id']: line['columns'] for line in result['lines']}
        self.assertAlmostEqual(lines['receivables'][-1] - before['receivables'][-1], 800)
        self.assertAlmostEqual(lines['overdue'][-1] - before['overdue'][-1], 800)
        self.assertAlmostEqual(lines['sales'][-1] - before['sales'][-1], 1000)
        self.assertAlmostEqual(lines['collected'][-1] - before['collected'][-1], 200)
        self.assertTrue(lines['days_late'][-1])
        self.assertTrue(lines['dso'][-1])
        self.assertEqual(self.env.ref('base_accounting_kit.menu_receivables_kpi').parent_id,
                         self.env.ref('account.account_reports_partners_reports_menu'))

