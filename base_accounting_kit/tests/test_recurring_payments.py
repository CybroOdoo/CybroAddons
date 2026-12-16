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

from dateutil.relativedelta import relativedelta

from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestRecurringPayments(AccountingKitTestCommon):
    """recurring templates creating real payments, each date once;
    Run Next Now and Skip Next; a failing template logged with an activity
    while the others run; journal entry templates unchanged; old entries
    linked on upgrade; Scheduled Entries (Post Now, Cancel Schedule)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t = cls.today
        cls.bank = cls.kit_journal('bank')
        cls.vendor = cls.env['res.partner'].create({'name': 'Kit RP Landlord'})
        cls.expense = cls.kit_account('expense')
        cls.Template = cls.env['account.recurring.payments']

    def payment_template(self, **vals):
        return self.Template.create(dict({
            'name': 'Rent', 'document_kind': 'payment', 'payment_direction': 'outbound',
            'partner_id': self.vendor.id, 'journal_id': self.bank.id, 'amount': 1200,
            'date': self.t - relativedelta(months=2), 'recurring_period': 'months',
            'recurring_interval': 1, 'journal_state': 'posted', 'state': 'running'}, **vals))

    def entry_template(self, **vals):
        return self.Template.create(dict({
            'name': 'Cleaning', 'debit_account': self.expense.id,
            'credit_account': self.bank.default_account_id.id,
            'journal_id': self.kit_journal('general').id, 'amount': 50,
            'date': self.t - relativedelta(months=1), 'recurring_period': 'months',
            'recurring_interval': 1, 'journal_state': 'draft', 'state': 'running'}, **vals))

    def test_payments_once_per_date(self):
        """Three months of a monthly payment template: three posted vendor
        payments, not created again by the next run."""
        template = self.payment_template()
        self.Template._cron_generate_entries()
        payments = template.run_ids.payment_id
        self.assertEqual(len(payments), 3)
        self.assertNotIn('draft', payments.mapped('state'))  # posted ("Generate as" Posted)
        self.assertEqual(set(payments.mapped('payment_type')), {'outbound'})
        self.assertEqual(payments.partner_id, self.vendor)
        self.assertEqual(sorted(payments.mapped('date')),
                         [self.t - relativedelta(months=n) for n in (2, 1, 0)])
        self.assertEqual(template.next_date, self.t + relativedelta(months=1))
        self.Template._cron_generate_entries()
        self.assertEqual(len(template.run_ids), 3)
        self.assertEqual(template.document_count, 3)
        with self.assertRaises(ValidationError):
            self.payment_template(partner_id=False)
        with self.assertRaises(ValidationError):
            self.payment_template(journal_id=self.kit_journal('general').id)

    def test_run_next_and_skip(self):
        """Run Next Now creates next month's payment today; Skip Next skips
        the month after; the next run creates neither."""
        template = self.payment_template(date=self.t + timedelta(days=5), journal_state='draft')
        action = template.action_run_next()
        payment = self.env['account.payment'].browse(action['res_id'])
        self.assertEqual((payment.date, payment.state), (self.t, 'draft'))
        self.assertEqual(template.run_ids.date, self.t + timedelta(days=5))
        template.action_skip_next()
        skipped = template.run_ids.filtered(lambda r: r.state == 'skipped')
        self.assertEqual(skipped.date, self.t + timedelta(days=5) + relativedelta(months=1))
        self.assertEqual(template.next_date, self.t + timedelta(days=5) + relativedelta(months=2))
        self.Template._cron_generate_entries()
        self.assertEqual(len(template.run_ids), 2)
        self.assertIn('skipped', template.message_ids.mapped('body')[0])

    @mute_logger('odoo.addons.base_accounting_kit.models.recurring_payments')
    def test_failure_logged_others_run(self):
        """A template whose journal is archived fails: Failed run with the
        error, chatter note, one activity for the responsible person; the
        other template still runs; fixing it lets the next run succeed."""
        broken_journal = self.env['account.journal'].create({'name': 'Kit RP Old', 'type': 'bank', 'code': 'KRPO'})
        broken = self.payment_template(journal_id=broken_journal.id, date=self.t)
        good = self.entry_template(date=self.t)
        broken_journal.action_archive()
        self.Template._cron_generate_entries()
        run = broken.run_ids
        self.assertEqual(run.state, 'failed')
        self.assertTrue(run.error)
        self.assertTrue(broken.last_run_failed)
        self.assertEqual(len(broken.activity_ids), 1)
        self.assertEqual(broken.activity_ids.user_id, self.env.user)
        self.assertEqual(good.run_ids.state, 'done')
        self.Template._cron_generate_entries()
        self.assertEqual(len(broken.activity_ids), 1)
        broken_journal.action_unarchive()
        self.Template._cron_generate_entries()
        self.assertEqual(broken.run_ids.state, 'done')
        self.assertFalse(broken.last_run_failed)
        broken_journal.action_archive()
        broken2 = self.payment_template(journal_id=broken_journal.id, date=self.t + timedelta(days=3))
        with self.assertRaises(UserError):  # run by hand: the error is shown, not logged
            broken2.action_run_next()

    def test_entry_templates_and_upgrade(self):
        """Journal entry templates still create entries (draft, with the
        template reference); entries made before the run history get Done runs."""
        template = self.entry_template()
        self.Template._cron_generate_entries()
        moves = template.run_ids.move_id
        self.assertEqual(len(moves), 2)
        self.assertEqual(set(moves.mapped('state')), {'draft'})
        self.assertEqual(set(moves.mapped('recurring_ref')),
                         {'%s/%s' % (template.id, template.date), '%s/%s' % (template.id, self.t)})
        old_move = moves[0]
        template.run_ids.sudo().unlink()  # users cannot delete the history
        self.assertEqual(self.Template._link_old_runs(), 2)
        self.assertIn(old_move, template.run_ids.move_id)
        self.assertEqual(self.Template._link_old_runs(), 0)
        template.user_id = self.env.ref('base.user_root')
        self.Template._link_old_runs()
        self.assertEqual(template.user_id, template.create_uid if template.create_uid != self.env.ref(
            'base.user_root') else self.env['res.users'])
        self.Template._cron_generate_entries()
        self.assertEqual(len(template.run_ids), 2)

    def test_scheduled_entries(self):
        """Scheduled Entries lists drafts set to post automatically; Post
        Now posts one whose date has come (core refuses earlier), Cancel
        Schedule keeps a draft without auto-post; read-only users can only
        look."""
        action = self.env.ref('base_accounting_kit.action_scheduled_entries')
        # dated today: its automatic posting has not run yet, Post Now posts it
        later = self.kit_entry(self.t, [(self.expense, 10, 0),
                                                             (self.bank.default_account_id, 0, 10)], post=False)
        later.auto_post = 'at_date'
        monthly = self.kit_entry(self.t + timedelta(days=25), [(self.expense, 20, 0),
                                                               (self.bank.default_account_id, 0, 20)], post=False)
        monthly.write({'auto_post': 'monthly', 'auto_post_until': self.t + relativedelta(months=6)})
        listed = self.env['account.move'].search(eval(action.domain))
        self.assertIn(later, listed)
        self.assertIn(monthly, listed)
        later.action_post()
        monthly.action_cancel_schedule()
        self.assertEqual(later.state, 'posted')
        self.assertEqual((monthly.state, monthly.auto_post), ('draft', 'no'))
        self.assertNotIn(monthly, self.env['account.move'].search(eval(action.domain)))
        reader = new_test_user(self.env, login='kit_rp_ro', groups='account.group_account_readonly,base.group_user',
                               company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        other = self.kit_entry(self.t + timedelta(days=30), [(self.expense, 5, 0),
                                                            (self.bank.default_account_id, 0, 5)], post=False)
        other.auto_post = 'at_date'
        with self.assertRaises(AccessError):
            other.with_user(reader).action_cancel_schedule()

    def test_month_end_does_not_drift(self):
        """dates are counted from the start, so a template started on
        31 January runs on 28 February, 31 March, 30 April (not the 28th
        for good); the same for recurring invoices and in the Cash Forecast;
        on upgrade, runs and next dates of the old way move to the right
        date without running a month twice."""
        template = self.entry_template(date=date(2025, 1, 31))
        self.assertEqual(template._schedule(date(2025, 5, 31)),
                         [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31), date(2025, 4, 30), date(2025, 5, 31)])
        self.assertEqual(template._schedule(date(2025, 5, 31), since=date(2025, 3, 1)),
                         [date(2025, 3, 31), date(2025, 4, 30), date(2025, 5, 31)])
        quarterly = self.entry_template(date=date(2024, 11, 30), recurring_interval=3)
        self.assertEqual(quarterly._schedule(date(2025, 8, 31)),
                         [date(2024, 11, 30), date(2025, 2, 28), date(2025, 5, 30), date(2025, 8, 30)])

        # Upgrade: runs of the old way (31 Jan, 28 Feb, 28 Mar) move to 31 Mar.
        Run = self.env['account.recurring.run'].sudo()
        for day in (date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 28)):
            Run.create({'template_id': template.id, 'date': day, 'state': 'done'})
        self.Template._align_runs_to_schedule()
        self.assertEqual(sorted(template.run_ids.mapped('date')),
                         [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31)])
        self.assertEqual(template._next_open_date(), date(2025, 4, 30))
        self.Template._align_runs_to_schedule()  # idempotent
        self.assertEqual(len(template.run_ids), 3)

        invoice = self.env['account.recurring.invoice'].create({
            'move_type': 'out_invoice', 'partner_id': self.vendor.id, 'interval_type': 'months',
            'date_start': date(2025, 1, 31),
            'line_ids': [Command.create({'name': 'Support', 'quantity': 1, 'price_unit': 100})]})
        self.assertEqual(invoice._next_date(date(2025, 1, 31)), date(2025, 2, 28))
        self.assertEqual(invoice._next_date(date(2025, 2, 28)), date(2025, 3, 31))
        self.assertEqual(invoice._next_date(date(2025, 3, 31)), date(2025, 4, 30))
        invoice.date_next = date(2025, 4, 28)  # drifted by the old way
        self.env['account.recurring.invoice']._align_next_dates()
        self.assertEqual(invoice.date_next, date(2025, 4, 30))
        self.env['account.recurring.invoice']._align_next_dates()
        self.assertEqual(invoice.date_next, date(2025, 4, 30))

