# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

from ..tools.phone import partner_number

_logger = logging.getLogger(__name__)


class WaCloudReminderRule(models.Model):
    _name = "wacloud.reminder.rule"
    _description = "WhatsApp Payment Reminder Rule"
    _check_company_auto = True
    _order = "days_overdue"

    name = fields.Char(required=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda s: s.env.company)
    days_overdue = fields.Integer(required=True)
    template_id = fields.Many2one("wacloud.template", required=True, check_company=True,
                                   domain="[('category', '=', 'utility')]")
    account_id = fields.Many2one("wacloud.account", required=True, check_company=True)
    min_amount = fields.Float(default=0.0)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    @api.model
    def _cron_send_reminders(self):
        if "account.move" not in self.env:
            return
        Move = self.env["account.move"]
        Log = self.env["wacloud.reminder.log"]
        today = fields.Date.today()
        Cron = self.env["ir.cron"]
        for rule in self.search([]):
            cutoff = fields.Date.subtract(today, days=rule.days_overdue)
            invoices = Move.search([
                ("company_id", "=", rule.company_id.id),
                ("move_type", "=", "out_invoice"), ("state", "=", "posted"),
                ("payment_state", "in", ("not_paid", "partial")),
                ("invoice_date_due", "<=", cutoff),
                ("amount_residual", ">=", rule.min_amount),
            ])
            already = set(Log.search([("rule_id", "=", rule.id),
                                      ("res_id", "in", invoices.ids)]).mapped("res_id"))
            for inv in invoices.filtered(lambda i: i.id not in already):
                partner = inv.partner_id
                number = partner_number(partner, rule.company_id)
                if not number:
                    continue
                try:
                    msg = self.env["wacloud.message"]._send_outbound(
                        rule.account_id, partner, number,
                        template=rule.template_id, record=inv)
                    # a transient failure is resent by the retry cron: log it
                    # too, or tomorrow's run would send a second reminder
                    if msg.state != "failed" or msg.is_retryable:
                        Log.create({
                            "company_id": rule.company_id.id, "rule_id": rule.id,
                            "res_id": inv.id, "partner_id": partner.id, "message_id": msg.id,
                        })
                except Exception:
                    # isolate one invoice's failure (e.g. report rendering)
                    # from the rest of the run
                    Cron._rollback_progress()
                    _logger.exception("wacloud: failed payment reminder rule=%s invoice=%s",
                                      rule.id, inv.id)
                # saved per invoice: a later crash must not resend this reminder
                Cron._commit_progress(1)
