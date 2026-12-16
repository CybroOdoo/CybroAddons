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

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .common import AccountingKitTestCommon


@tagged('post_install', '-at_install')
class TestFollowup(AccountingKitTestCommon):
    """Payment follow-up: open invoices of the customer and its
    contacts, totals in company currency, status, escalation, reset on
    payment, letter and email with overdue invoices only, query count."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref('base.EUR')
        cls.eur.active = True
        cls.env['res.currency.rate'].create({
            'currency_id': cls.eur.id, 'rate': 0.5, 'name': cls.today - timedelta(days=400),
            'company_id': cls.company.id})
        followup = cls.env['account.followup'].search([('company_id', '=', cls.company.id)], limit=1) \
            or cls.env['account.followup'].create({'company_id': cls.company.id})
        followup.followup_line_ids.unlink()
        followup.is_default_plan = True
        cls.plan = followup
        cls.level1 = cls.env['followup.line'].create(
            {'name': 'L1', 'delay': 10, 'followup_id': followup.id, 'send_email': False})
        cls.level2 = cls.env['followup.line'].create(
            {'name': 'L2', 'delay': 30, 'followup_id': followup.id, 'send_email': False})
        cls.acme = cls.env['res.partner'].create({'name': 'Kit Acme', 'is_company': True})
        cls.john = cls.env['res.partner'].create({'name': 'John', 'parent_id': cls.acme.id})

    def invoice(self, partner, amount, due_days, state='posted', currency=None):
        due = self.today - timedelta(days=due_days)
        move = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': partner.id,
            'invoice_date': self.today - timedelta(days=max(due_days, 0) + 1),
            'currency_id': (currency or self.company.currency_id).id,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.invoice_date_due = due
        if state in ('posted', 'cancel'):
            move.action_post()
            move.invoice_date_due = due
        if state == 'cancel':
            move.button_cancel()
        return move

    def pay(self, move, amount=None):
        values = {'payment_date': self.today}
        if amount:
            values['amount'] = amount
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create(values).action_create_payments()

    def render_letter(self, partner):
        report = self.env.ref('base_accounting_kit.action_report_followup_letter')
        html = report._render_qweb_html(report.report_name, partner.ids)[0].decode()
        return html[html.find('<tbody'):html.find('</tbody>')]

    def test_open_invoices_and_totals(self):
        """Posted open invoices of the customer and its contacts (partly
        paid included, drafts / cancelled / other companies out), totals in
        company currency, overdue list, letter and email with overdue only."""
        overdue = self.invoice(self.acme, 1000, 40)
        contact = self.invoice(self.john, 500, 5)
        draft = self.invoice(self.acme, 700, 50, 'draft')
        cancelled = self.invoice(self.acme, 300, 50, 'cancel')
        partial = self.invoice(self.acme, 400, 20)
        self.pay(partial, 100)
        future_eur = self.invoice(self.acme, 200, -10, currency=self.eur)
        acme = self.acme
        self.assertEqual(set(acme.invoice_list.ids), {overdue.id, contact.id, partial.id, future_eur.id})
        self.assertNotIn(draft, acme.invoice_list)
        self.assertNotIn(cancelled, acme.invoice_list)
        self.assertEqual(partial.payment_state, 'partial')
        self.assertAmount(acme.total_due, 2200)
        self.assertAmount(acme.total_overdue, 1800)
        self.assertEqual(acme.followup_status, 'in_need_of_action')
        self.assertEqual(acme.next_reminder_date, self.today - timedelta(days=30))
        self.assertEqual(set(acme.overdue_invoice_ids.ids), {overdue.id, contact.id, partial.id})
        letter = self.render_letter(acme)
        self.assertIn(overdue.name, letter)
        self.assertNotIn(future_eur.name, letter)
        mail = self.env.ref('base_accounting_kit.mail_template_followup')._render_field('body_html', acme.ids)[acme.id]
        self.assertIn(overdue.name, mail)
        self.assertNotIn(future_eur.name, mail)
        self.assertFalse(self.john.invoice_list)
        self.assertEqual(self.john.followup_status, 'no_action_needed')
        need = self.env['res.partner'].search([('followup_status', '=', 'in_need_of_action')])
        self.assertIn(acme, need)
        self.assertNotIn(self.john, need)

    def test_escalation_and_reset(self):
        """each invoice goes through the steps one by one; the
        customer is sent the most advanced step due; a new overdue invoice
        starts at the first step while an older one keeps its step; the
        cron sends what is due."""
        invoice = self.invoice(self.acme, 1000, 40)
        acme = self.acme
        self.assertEqual(acme._get_next_followup_line(), self.level1)
        acme._send_followup()
        self.assertEqual(invoice.reminder_step_id, self.level1)
        self.assertEqual(invoice.reminder_step_date, self.today)
        acme.invalidate_recordset()
        self.assertEqual(acme.followup_level_id, self.level1)
        self.assertEqual(acme._get_next_followup_line(), self.level2)
        acme._send_followup()
        acme.invalidate_recordset()
        self.assertEqual(invoice.reminder_step_id, self.level2)
        self.assertFalse(acme._get_next_followup_line())
        self.assertEqual(acme.followup_status, 'with_overdue_invoices')
        newer = self.invoice(self.acme, 250, 15)
        acme.invalidate_recordset()
        self.assertEqual(acme._get_next_followup_line(), self.level1)
        acme._send_followup()
        self.assertEqual((invoice.reminder_step_id, newer.reminder_step_id), (self.level2, self.level1))
        acme.invalidate_recordset()
        self.assertEqual(acme.followup_level_id, self.level2)
        self.pay(invoice)
        self.pay(newer)
        acme.invalidate_recordset()
        self.assertFalse(acme.followup_level_id)
        third = self.invoice(self.acme, 90, 12)
        self.env.invalidate_all()
        self.env['res.partner']._cron_send_followups()
        self.assertEqual(third.reminder_step_id, self.level1)

    def test_plans(self):
        """a new company gets the three starter steps as its
        default plan; one default per company; a customer can follow
        another plan of the company; a step can create a task for the
        salesperson."""
        company = self.env['res.company'].create({'name': 'Kit Plan Company'})
        starter = self.env['account.followup'].search([('company_id', '=', company.id)])
        self.assertEqual(len(starter), 1)
        self.assertTrue(starter.is_default_plan)
        self.assertEqual(starter.followup_line_ids.sorted('delay').mapped('delay'), [7, 21, 45])
        self.assertTrue(starter.followup_line_ids.sorted('delay')[-1].creates_task)
        with self.assertRaises(ValidationError):
            self.env['account.followup'].create({'name': 'Second default', 'company_id': company.id,
                                                 'is_default_plan': True})
        strict = self.env['account.followup'].create({'name': 'Strict', 'company_id': self.company.id})
        call = self.env['followup.line'].create({
            'name': 'Call now', 'delay': 3, 'followup_id': strict.id, 'send_email': False,
            'creates_task': True, 'task_note': 'Call the customer'})
        salesperson = self.env['res.users'].create({
            'name': 'Kit Salesperson', 'login': 'kit_salesperson',
            'group_ids': [Command.set(self.env.ref('base.group_user').ids)]})
        self.acme.write({'reminder_plan_id': strict.id, 'user_id': salesperson.id})
        invoice = self.invoice(self.acme, 400, 5)
        acme = self.acme
        self.assertEqual(acme._get_next_followup_line(), call)
        acme._send_followup()
        self.assertEqual(invoice.reminder_step_id, call)
        task = acme.activity_ids.filtered(lambda a: a.user_id == salesperson)
        self.assertEqual(len(task), 1)
        self.assertIn('Call the customer', str(task.note))

    def test_collection_details(self):
        """a promised payment date holds the reminders until it
        passes; paused follow-ups stop them; a disputed invoice stays due
        but is not overdue nor reminded; the collector gets the tasks."""
        old = self.invoice(self.acme, 1000, 40)
        disputed = self.invoice(self.acme, 300, 60)
        acme = self.acme
        disputed.write({'in_dispute': True, 'dispute_note': 'Wrong quantity'})
        acme.invalidate_recordset()
        self.assertAmount(acme.total_due, 1300)
        self.assertAmount(acme.total_overdue, 1000)
        self.assertEqual(acme.overdue_invoice_ids, old)
        mail = self.env.ref('base_accounting_kit.mail_template_followup')._render_field('body_html', acme.ids)[acme.id]
        self.assertNotIn(disputed.name, mail)
        acme.payment_promise_date = self.today + timedelta(days=5)
        acme.invalidate_recordset()
        self.assertEqual(acme.followup_status, 'with_overdue_invoices')
        self.assertFalse(acme._get_next_followup_line())
        self.assertEqual(acme.next_reminder_date, self.today + timedelta(days=6))
        acme.payment_promise_date = self.today - timedelta(days=1)
        acme.invalidate_recordset()
        self.assertEqual(acme.followup_status, 'in_need_of_action')
        self.assertEqual(acme._get_next_followup_line(), self.level1)
        acme.write({'followup_paused': True, 'followup_pause_reason': 'Payment plan agreed'})
        acme.invalidate_recordset()
        self.assertEqual(acme.followup_status, 'with_overdue_invoices')
        self.assertFalse(acme.next_reminder_date)
        self.env['res.partner']._cron_send_followups()
        self.assertFalse(old.reminder_step_id)
        acme.followup_paused = False
        collector = self.env['res.users'].create({
            'name': 'Kit Collector', 'login': 'kit_collector',
            'group_ids': [Command.set(self.env.ref('account.group_account_user').ids)]})
        acme.collector_id = collector
        self.level1.write({'creates_task': True, 'task_note': 'Call about the overdue invoice'})
        acme.invalidate_recordset()
        acme._send_followup()
        self.assertEqual(old.reminder_step_id, self.level1)
        self.assertFalse(disputed.reminder_step_id)
        self.assertTrue(acme.activity_ids.filtered(lambda a: a.user_id == collector))
        mine = self.env['res.partner'].with_user(collector).search([('collector_id', '=', collector.id)])
        self.assertIn(acme, mine)

    def test_carry_over_partner_level(self):
        """Upgrade: the level of earlier versions (one per customer)
        moves to the customer's overdue invoices that reached it."""
        old = self.invoice(self.acme, 500, 35)
        young = self.invoice(self.acme, 200, 5)
        self.env.flush_all()
        self.cr.execute("ALTER TABLE res_partner ADD COLUMN IF NOT EXISTS followup_level_id integer")
        self.cr.execute("UPDATE res_partner SET followup_level_id = %s WHERE id = %s", (self.level2.id, self.acme.id))
        self.assertEqual(self.env['res.partner']._carry_over_partner_levels(), 1)
        self.assertEqual((old.reminder_step_id, young.reminder_step_id), (self.level2, self.env['followup.line']))
        self.assertEqual(self.env['res.partner']._carry_over_partner_levels(), 0)

    def test_letter_excludes_drafts(self):
        """The letter lists open invoices, never drafts."""
        invoice = self.invoice(self.acme, 250, 15)
        self.invoice(self.acme, 777, 60, 'draft')
        body = self.render_letter(self.acme)
        self.assertIn(invoice.name, body)
        self.assertNotIn('777.00', body)

    def test_filters_for_accountants(self):
        """The follow-up filters of the contacts search show only to users
        who may read follow-up levels (billing users got an access error)."""
        view = self.env.ref('base.view_res_partner_filter').id
        billing = new_test_user(self.env, login='kit_fu_billing', groups='account.group_account_invoice')
        accountant = new_test_user(self.env, login='kit_fu_accountant', groups='account.group_account_user')
        for user, shown in ((billing, False), (accountant, True)):
            arch = self.env['res.partner'].with_user(user).get_view(view, 'search')['arch']
            self.assertEqual('filter_with_overdue_invoices' in arch, shown, user.login)
            self.assertEqual('filter_in_need_of_action' in arch, shown, user.login)

    def refund(self, partner, amount):
        move = self.env['account.move'].create({
            'move_type': 'out_refund', 'partner_id': partner.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'credit', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        return move

    def test_credit_notes(self):
        """an open credit note reduces the totals and is listed in
        the letter and email as a credit; credits covering the overdue
        amount stop the reminders."""
        invoice = self.invoice(self.acme, 1000, 40)
        credit = self.refund(self.acme, 300)
        acme = self.acme
        self.assertEqual(acme.followup_credit_ids, credit)
        self.assertAmount(acme.total_due, 700)
        self.assertAmount(acme.total_overdue, 700)
        self.assertEqual(acme.followup_status, 'in_need_of_action')
        self.assertEqual(acme.overdue_invoice_ids, invoice)
        report = self.env.ref('base_accounting_kit.action_report_followup_letter')
        letter = report._render_qweb_html(report.report_name, acme.ids)[0].decode()
        self.assertIn(credit.name, letter)
        self.assertIn('Total overdue, after credits', letter)
        mail = self.env.ref('base_accounting_kit.mail_template_followup')._render_field('body_html', acme.ids)[acme.id]
        self.assertIn(credit.name, mail)
        self.assertIn('after credits', mail)
        self.refund(self.acme, 800)
        acme.invalidate_recordset()
        self.assertAmount(acme.total_overdue, -100)
        self.assertEqual(acme.followup_status, 'no_action_needed')
        self.assertFalse(acme._get_next_followup_line())

    def received(self, partner, amount, days_ago):
        """A customer payment not matched to any invoice (an entry crediting
        the receivable account)."""
        return self.kit_entry(self.today - timedelta(days=days_ago), [
            (self.kit_account('asset_cash'), amount, 0),
            (self.company_data['default_account_receivable'], 0, amount, partner),
        ])

    def test_outstanding_payments(self):
        """a payment not matched to an invoice reduces the totals
        like a credit note and is listed in the letter and email; a payment
        dated after today does not count yet; covering the overdue amount
        stops the reminders."""
        self.invoice(self.acme, 1000, 40)
        advance = self.received(self.john, 400, 3)
        later = self.received(self.acme, 250, -7)
        acme = self.acme
        self.assertEqual(acme.followup_payment_line_ids.move_id, advance)
        self.assertNotIn(later, acme.followup_payment_line_ids.move_id)
        self.assertAmount(acme.total_due, 600)
        self.assertAmount(acme.total_overdue, 600)
        self.assertEqual(acme.followup_status, 'in_need_of_action')
        report = self.env.ref('base_accounting_kit.action_report_followup_letter')
        letter = report._render_qweb_html(report.report_name, acme.ids)[0].decode()
        self.assertIn(advance.name, letter)
        self.assertIn('Total overdue, after credits', letter)
        mail = self.env.ref('base_accounting_kit.mail_template_followup')._render_field('body_html', acme.ids)[acme.id]
        self.assertIn(advance.name, mail)
        self.assertIn('after credits', mail)
        self.received(self.acme, 600, 1)
        acme.invalidate_recordset()
        self.assertAmount(acme.total_overdue, 0)
        self.assertEqual(acme.followup_status, 'no_action_needed')
        self.assertFalse(acme._get_next_followup_line())

    def test_cron_per_company(self):
        """the scheduled action sends each company's own levels to
        the customers of that company."""
        other = self.setup_other_company()['company']
        plan = self.env['account.followup'].search([('company_id', '=', other.id), ('is_default_plan', '=', True)])
        plan.followup_line_ids.unlink()
        other_level = self.env['followup.line'].create(
            {'name': 'Other L1', 'delay': 5, 'followup_id': plan.id, 'send_email': False})
        customer = self.env['res.partner'].create({'name': 'Kit Other Customer', 'is_company': True})
        move = self.env['account.move'].with_company(other).create({
            'move_type': 'out_invoice', 'partner_id': customer.id,
            'invoice_date': self.today - timedelta(days=30),
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 100,
                                                 'tax_ids': [Command.clear()]})]})
        move.action_post()
        move.invoice_date_due = self.today - timedelta(days=20)
        self.invoice(self.acme, 1000, 40)
        acme_invoice = self.acme.invoice_list
        self.env['res.partner']._cron_send_followups()
        self.assertEqual(move.reminder_step_id, other_level)
        self.assertEqual(acme_invoice.reminder_step_id, self.level1)

    def test_refresh_email_template(self):
        """Upgrade: the unedited original email body gets the open
        credits and outstanding payments; an edited body is left as it is
        (the 20.0.3.0.0 body is recognised by its fingerprint)."""
        template = self.env.ref('base_accounting_kit.mail_template_followup')
        old = ('<p>According to our records, the following invoices are still unpaid.</p>'
               '<t t-foreach="object.overdue_invoice_ids" t-as="inv"><t t-out="inv.name"/></t>')
        template.body_html = old
        self.assertTrue(self.env['res.partner']._refresh_followup_template())
        self.assertIn('followup_credit_ids', str(template.body_html))
        self.assertIn('followup_payment_line_ids', str(template.body_html))
        # the current body is left alone, so is an edited one
        self.assertFalse(self.env['res.partner']._refresh_followup_template())
        template.body_html = '<p>Our own reminder</p>'
        self.assertFalse(self.env['res.partner']._refresh_followup_template())
        self.assertEqual(str(template.body_html), '<p>Our own reminder</p>')
        edited = ('<p>According to our records, the following invoices are still due.</p>'
                  '<t t-foreach="object.followup_credit_ids" t-as="credit"/>')
        template.body_html = edited
        self.assertFalse(self.env['res.partner']._refresh_followup_template())

    def test_statement_lists_new_contact(self):
        """Open invoices / bills of the statement: empty for a contact not
        saved yet (no NewId in a search domain), filled once saved."""
        with self.assertNoLogs('odoo.domains', level='WARNING'):
            form = Form(self.env['res.partner'])
            form.name = 'Kit New Contact'
            self.assertFalse(form.customer_report_ids)
            self.assertFalse(form.vendor_statement_ids)
        invoice = self.invoice(self.acme, 120, 10)
        self.assertIn(invoice, self.acme.customer_report_ids)

    def test_query_count(self):
        """The follow-up list reads totals and status with a constant number
        of queries (5 or 50 customers)."""
        customers = self.env['res.partner'].create([{'name': 'Kit Perf %d' % k, 'is_company': True} for k in range(50)])
        moves = self.env['account.move'].create([{
            'move_type': 'out_invoice', 'partner_id': partner.id,
            'invoice_date': self.today - timedelta(days=20), 'invoice_date_due': self.today - timedelta(days=12),
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 10, 'tax_ids': [Command.clear()]})]}
            for partner in customers])
        moves.action_post()
        self.env.flush_all()

        def count(n):
            records = customers[:n]
            self.env.invalidate_all()
            start = self.cr.sql_log_count
            records.read(['total_due', 'total_overdue', 'followup_status'])
            return self.cr.sql_log_count - start

        count(5)  # warm-up: first call fills the caches of the ORM
        self.assertLessEqual(count(50), count(5) + 2)

    def test_send_dialog(self):
        """the send dialog is filled from the due step (invoice
        address, template subject and body, overdue invoice PDFs and the
        letter); what is edited there is sent, the files land on the
        customer and the invoices move to their step."""
        self.level1.write({'send_email': True, 'include_invoice_pdfs': True, 'include_letter': True})
        self.acme.email = 'acme@example.com'
        billing = self.env['res.partner'].create({
            'name': 'Acme Billing', 'parent_id': self.acme.id, 'type': 'invoice',
            'email': 'billing@example.com'})
        invoice = self.invoice(self.acme, 1000, 40)
        dialog = self.env['followup.dispatch'].with_context(default_partner_id=self.acme.id).create({})
        self.assertEqual(dialog.step_id, self.level1)
        self.assertEqual(dialog.recipient_ids, billing)
        self.assertIn(invoice.name, dialog.body)
        self.assertEqual(len(dialog.attachment_ids), 2)
        self.assertTrue(all(dialog.attachment_ids.mapped('raw')))
        letter = dialog.attachment_ids.filtered(lambda a: a.name.startswith('Reminder'))
        dialog.write({'subject': 'Kit overdue notice', 'attachment_ids': [Command.unlink(letter.id)]})
        dialog.action_send()
        message = self.acme.message_ids.filtered(lambda m: m.subject == 'Kit overdue notice')
        self.assertEqual(message.partner_ids, billing)
        self.assertEqual(len(message.attachment_ids), 1)
        self.assertEqual(message.attachment_ids.res_model, 'res.partner')
        self.assertEqual(message.attachment_ids.res_id, self.acme.id)
        self.assertEqual(invoice.reminder_step_id, self.level1)
        self.acme.invalidate_recordset()
        dialog = self.env['followup.dispatch'].with_context(default_partner_id=self.acme.id).create({})
        self.assertEqual(dialog.step_id, self.level2)
        self.assertFalse(dialog.send_email)
        dialog.action_send()
        self.acme.invalidate_recordset()
        with self.assertRaises(UserError):
            self.env['followup.dispatch'].with_context(default_partner_id=self.acme.id).create({})

    def test_send_due_followups(self):
        """the list action sends to the selected customers: an
        email for a customer with an address, a letter to print for one
        without, nothing due skipped; the letters download as one PDF."""
        self.level1.send_email = True
        self.acme.email = 'acme@example.com'
        no_email = self.env['res.partner'].create({'name': 'Kit No Email', 'is_company': True})
        idle = self.env['res.partner'].create({'name': 'Kit Idle', 'is_company': True})
        acme_invoice = self.invoice(self.acme, 1000, 15)
        letter_invoice = self.invoice(no_email, 500, 15)
        self.invoice(idle, 300, -5)
        partners = self.acme | no_email | idle
        self.company.external_report_layout_id = self.env.ref('web.external_layout_standard')
        self.env.invalidate_all()
        action = partners.action_send_due_followups()
        self.assertEqual(action['type'], 'ir.actions.report')
        self.assertEqual(action['context']['active_ids'], no_email.ids)
        self.assertEqual((acme_invoice.reminder_step_id, letter_invoice.reminder_step_id),
                         (self.level1, self.level1))
        self.assertTrue(self.acme.message_ids.filtered(lambda m: m.message_type == 'comment' and m.partner_ids))
        self.env.invalidate_all()
        action = partners.action_send_due_followups()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('3 skipped', action['params']['message'])

    def test_daily_sending(self):
        """the scheduled action skips the plans without Daily
        Sending; a letter to print is left in the customer's chatter."""
        self.level1.print_letter = True
        invoice = self.invoice(self.acme, 1000, 40)
        self.plan.daily_sending = False
        self.env.invalidate_all()
        self.env['res.partner']._cron_send_followups()
        self.assertFalse(invoice.reminder_step_id)
        self.plan.daily_sending = True
        self.env.invalidate_all()
        self.env['res.partner']._cron_send_followups()
        self.assertEqual(invoice.reminder_step_id, self.level1)
        note = self.acme.message_ids.filtered(lambda m: m.attachment_ids)
        self.assertEqual(len(note), 1)
        self.assertTrue(note.attachment_ids.raw)

    def test_collection_analysis(self):
        """one row per open customer invoice with its age bucket,
        last step, credit controller per company and dispute; paid
        invoices and other companies' invoices are not shown."""
        accountant = new_test_user(self.env, login='kit_collect', groups='account.group_account_user',
                                   company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        self.acme.collector_id = accountant
        ages = {-5: 'not_due', 15: 'days_1_30', 45: 'days_31_60', 75: 'days_61_90', 120: 'days_over_90'}
        moves = {days: self.invoice(self.acme, 100 + days, days) for days in ages}
        moves[45].write({'in_dispute': True, 'reminder_step_id': self.level1.id})
        paid = self.invoice(self.acme, 50, 20)
        self.pay(paid)
        other = self.setup_other_company()['company']
        other_move = self.env['account.move'].with_company(other).create({
            'move_type': 'out_invoice', 'partner_id': self.acme.id, 'invoice_date': self.today,
            'invoice_line_ids': [Command.create({'name': 'x', 'quantity': 1, 'price_unit': 70,
                                                 'tax_ids': [Command.clear()]})]})
        other_move.action_post()
        self.env.flush_all()
        rows = self.env['collection.analysis'].with_user(accountant).search([('partner_id', '=', self.acme.id)])
        self.assertEqual(rows.move_id, self.env['account.move'].concat(moves.values()))
        for days, aging in ages.items():
            row = rows.filtered(lambda r: r.move_id == moves[days])
            self.assertEqual(row.aging, aging)
            self.assertEqual(row.days_overdue, max(days, 0))
            self.assertAmount(row.amount_residual, 100 + days)
            self.assertEqual(row.collector_id, accountant)
        # days counted from the user's own date, not the database's UTC date:
        # far ahead of UTC (UTC+14) and far behind (UTC-11)
        for tz in ('Pacific/Kiritimati', 'Pacific/Pago_Pago'):
            accountant.tz = tz
            self.env.invalidate_all()  # rows already read with the earlier date
            user_today = fields.Date.context_today(self.env['res.partner'].with_user(accountant))
            Aging = self.env['collection.analysis'].with_user(accountant)
            for row in Aging.search([('partner_id', '=', self.acme.id)]):
                self.assertEqual(row.days_overdue, max((user_today - row.invoice_date_due).days, 0), tz)
            due_yesterday = self.invoice(self.acme, 10, 0)
            due_yesterday.invoice_date_due = user_today - timedelta(days=1)
            self.env.flush_all()
            self.env.invalidate_all()
            row = Aging.search([('move_id', '=', due_yesterday.id)])
            self.assertEqual((row.days_overdue, row.aging), (1, 'days_1_30'), tz)
        disputed = rows.filtered('in_dispute')
        self.assertEqual(disputed.move_id, moves[45])
        self.assertEqual(disputed.reminder_step_id, self.level1)
        # the credit controller is per company: none set for the other one
        all_rows = self.env['collection.analysis'].search([('move_id', '=', other_move.id)])
        self.assertFalse(all_rows.collector_id)
        groups = self.env['collection.analysis'].with_user(accountant).formatted_read_group(
            [('partner_id', '=', self.acme.id)], ['aging'], ['amount_residual:sum'])
        self.assertEqual(len(groups), 5)
        self.assertEqual(rows[:1].action_open_invoice()['res_id'], rows[:1].move_id.id)

    def test_collections_menu(self):
        """Collections menu: To Remind lists customers with a step
        due, All Customers those with open invoices."""
        self.invoice(self.acme, 1000, 40)
        idle = self.env['res.partner'].create({'name': 'Kit Not Due', 'is_company': True})
        self.invoice(idle, 300, -5)
        nobody = self.env['res.partner'].create({'name': 'Kit Nothing Open', 'is_company': True})
        Partner = self.env['res.partner']
        all_customers = Partner.search([('invoice_list', '!=', False)])
        self.assertIn(self.acme, all_customers)
        self.assertIn(idle, all_customers)
        self.assertNotIn(nobody, all_customers)
        self.assertIn(nobody, Partner.search([('invoice_list', '=', False)]))
        to_remind = Partner.search([('followup_status', '=', 'in_need_of_action')])
        self.assertIn(self.acme, to_remind)
        self.assertNotIn(idle, to_remind)
        menu = self.env.ref('base_accounting_kit.menu_collections')
        self.assertEqual(menu.parent_id, self.env.ref('account.menu_finance'))
        self.assertEqual({child.action.res_model for child in menu.child_id
                          if child.action._name == 'ir.actions.act_window'},
                         {'res.partner', 'collection.analysis', 'account.followup',
                          'account.followup.history', 'account.payment.promise'})
        overview = self.env.ref('base_accounting_kit.menu_followup_overview')
        self.assertEqual(overview.parent_id, menu)
        self.assertEqual(overview.action.params['model'], 'account.dynamic.report.followup')

    def test_replace_shipped_level(self):
        """Upgrade: a follow-up holding only the untouched level shipped by
        20.0.2.1.0 ("Reminder", 5 days, email and letter) gets the starter
        levels, the old level becoming the first so its invoices keep it;
        an edited level is left alone; running it again changes nothing."""
        company = self.env['res.company'].create({'name': 'Kit Old Level Company'})
        plan = self.env['account.followup'].search([('company_id', '=', company.id)])
        plan.followup_line_ids.unlink()
        old = self.env['followup.line'].create({
            'name': 'Reminder', 'delay': 5, 'send_email': True, 'print_letter': True, 'followup_id': plan.id})
        edited_plan = self.env['account.followup'].create({'name': 'Edited', 'company_id': company.id})
        edited = self.env['followup.line'].create({
            'name': 'Reminder', 'delay': 8, 'send_email': True, 'print_letter': True,
            'followup_id': edited_plan.id})
        invoice = self.invoice(self.acme, 100, 10)
        invoice.reminder_step_id = old
        self.env['account.followup']._ensure_followup_plans(company)
        levels = plan.followup_line_ids.sorted('delay')
        self.assertEqual(levels.mapped('delay'), [7, 21, 45])
        self.assertEqual(levels[0], old)
        self.assertEqual(old.name, 'Friendly reminder')
        self.assertFalse(old.print_letter)
        self.assertEqual(invoice.reminder_step_id, old)
        self.assertTrue(levels[2].creates_task)
        self.assertEqual(edited_plan.followup_line_ids, edited)
        self.assertEqual(edited.delay, 8)
        self.env['account.followup']._ensure_followup_plans(company)
        self.assertEqual(len(plan.followup_line_ids), 3)
