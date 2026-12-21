# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
#############################################################################
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, format_datetime

from .stock_picking import CUSTOMER_DOCS, STAGE_ORDER

DELAY_REASONS = [
    ('docs', "Customer documents late"),
    ('payment', "Customer payment"),
    ('customer', "Customer request"),
    ('carrier', "Carrier"),
    ('customs', "Customs"),
    ('other', "Other"),
]
# what the customer is told, in simple words (never the carrier's name)
DELAY_REASON_TEXT = {
    'docs': "some of the documents were not received in time",
    'payment': "the payment was not received in time",
    'customer': "you asked for a change",
    'carrier': "the carrier had to change its plan",
    'customs': "the customs clearance needs more time",
    'other': "the plan had to change",
}
CUSTOMER_FILE_FIELDS = sorted({info['file'] for info in CUSTOMER_DOCS.values()})
IN_TRANSIT = STAGE_ORDER.index('in_transit')


class StockPicking(models.Model):
    """Late customer documents: the flag, the reminders and the re-planned dates."""
    _inherit = 'stock.picking'

    freight_docs_overdue = fields.Boolean(
        string="Documents Late", compute='_compute_freight_docs_overdue', store=True, index=True,
        help="The date the customer's documents were due has passed and some are still missing or not verified.")
    freight_docs_overdue_notified = fields.Boolean(copy=False, readonly=True)
    freight_docs_reminders_sent = fields.Char(
        copy=False, readonly=True, help="The reminders already e-mailed to the customer: before, due, overdue.")
    freight_original_pickup_date = fields.Datetime(
        string="Original Pickup Date", copy=False, readonly=True, help="The pickup date first promised to the customer.")
    freight_original_eta = fields.Datetime(
        string="Original ETA", copy=False, readonly=True, help="The arrival date first promised to the customer.")
    freight_dates_confirm = fields.Selection(
        [('none', "Not asked"), ('pending', "Waiting for the customer"), ('accepted', "Accepted by the customer")],
        string="New Dates", default='none', copy=False, readonly=True,
        help="After the dates are re-planned the customer is asked to accept the new dates.")
    freight_dates_confirm_date = fields.Datetime(string="New Dates Accepted On", copy=False, readonly=True)
    freight_cancel_requested = fields.Boolean(string="Cancellation Requested", copy=False, readonly=True, index=True)
    freight_cancel_request_reason = fields.Text(string="Cancellation Reason", copy=False, readonly=True)
    freight_cancel_request_date = fields.Datetime(string="Cancellation Requested On", copy=False, readonly=True)
    freight_delay_reason = fields.Selection(DELAY_REASONS, string="Delay Reason", copy=False, readonly=True)
    freight_delay_days = fields.Integer(string="Delay (days)", copy=False, readonly=True,
                                        help="How many days the pickup moved from the date first promised.")

    @api.depends('is_freight', 'state', 'freight_stage', 'freight_docs_due_date', 'freight_docs_signature',
                 'freight_customer_doc_check_ids.state', *CUSTOMER_FILE_FIELDS)
    def _compute_freight_docs_overdue(self):
        today = fields.Date.context_today(self)
        for picking in self:
            picking.freight_docs_overdue = bool(
                picking.is_freight and picking.freight_docs_due_date and picking.freight_docs_due_date < today
                and picking.state not in ('done', 'cancel') and picking.freight_stage != 'delivered'
                and picking._freight_outstanding_customer_docs())

    def write(self, vals):
        if 'freight_docs_due_date' in vals:
            # a new due date starts the reminders again
            vals = dict(vals, freight_docs_reminders_sent=False, freight_docs_overdue_notified=False)
        return super().write(vals)

    # ------------------------------------------------------------------
    # the daily follow-up: flag, activity, reminders
    # ------------------------------------------------------------------
    @api.model
    def _cron_freight_docs_follow_up(self):
        """Refresh the "Documents late" flag (a date passing changes nothing in the database by itself), tell the
        salesperson once, and e-mail the customer the reminders."""
        today = fields.Date.context_today(self)
        shipments = self.search([('is_freight', '=', True), ('state', 'not in', ('done', 'cancel')),
                                 ('freight_stage', '!=', 'delivered'), ('freight_docs_due_date', '!=', False)])
        shipments._freight_docs_refresh_overdue()
        shipments._freight_docs_send_reminders(today)

    def _freight_docs_refresh_overdue(self):
        """Recompute the flag, then create the salesperson's activity once when a shipment became late."""
        self.env.add_to_compute(self._fields['freight_docs_overdue'], self)
        self.flush_recordset(['freight_docs_overdue'])
        for picking in self:
            if not picking.freight_docs_overdue:
                if picking.freight_docs_overdue_notified:
                    picking.sudo().freight_docs_overdue_notified = False
                continue
            if picking.freight_docs_overdue_notified:
                continue
            user = picking.user_id or picking.freight_sale_id.user_id
            if user:
                picking.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=user.id,
                    summary=_("Customer documents are late"),
                    note=_("The documents of %(name)s were due on %(date)s and are still missing: %(docs)s. "
                           "Ask the customer, or re-plan the dates.",
                           name=picking.name, date=format_date(self.env, picking.freight_docs_due_date),
                           docs="; ".join(picking._freight_outstanding_customer_docs())))
                picking.sudo().freight_docs_overdue_notified = True

    def _freight_docs_reminder_kind(self, today):
        """Which reminder is due today (before / due / overdue), False when none; never one already sent."""
        self.ensure_one()
        sent = (self.freight_docs_reminders_sent or '').split(',')
        days = (self.freight_docs_due_date - today).days
        kind = 'before' if days in (1, 2) else 'due' if days == 0 else 'overdue' if days < 0 else False
        return kind if kind and kind not in sent else False

    def _freight_docs_send_reminders(self, today):
        templates = {
            'before': self.env.ref('freight_management_system.mail_template_freight_docs_reminder'),
            'due': self.env.ref('freight_management_system.mail_template_freight_docs_reminder'),
            'overdue': self.env.ref('freight_management_system.mail_template_freight_docs_overdue'),
        }
        for picking in self:
            kind = picking._freight_docs_reminder_kind(today)
            if not kind or not picking.owner_id.email or not picking._freight_outstanding_customer_docs():
                continue
            templates[kind].with_context(freight_reminder=kind).send_mail(picking.id, force_send=False)
            sent = [k for k in (picking.freight_docs_reminders_sent or '').split(',') if k] + [kind]
            picking.sudo().with_context(mail_notrack=True).write({'freight_docs_reminders_sent': ','.join(sent)})
            # (the due date did not change: the write above only records the reminder)
            picking.sudo().message_post(
                body=_("Reminder e-mailed to the customer: %s.", {
                    'before': _("documents due soon"), 'due': _("documents due today"),
                    'overdue': _("documents are late")}[kind]), subtype_xmlid='mail.mt_note')

    def _freight_docs_rule_text(self):
        """The rule the customer agrees to with the quotation."""
        self.ensure_one()
        if not self.freight_docs_due_date:
            return ''
        return _("The dates in this quotation are valid only if the documents arrive by %s. Late documents move the "
                 "pickup and arrival dates, and any carrier cancellation, rebooking or storage charges are billed "
                 "to you.", format_date(self.env, self.freight_docs_due_date, lang_code=self.owner_id.lang,
                                        date_format='d MMM y'))

    # ------------------------------------------------------------------
    # re-planning the dates
    # ------------------------------------------------------------------
    def action_freight_replan(self):
        """Open the form where the new dates are chosen (before the cargo is in transit)."""
        self.ensure_one()
        self._freight_check_can_replan()
        return {
            'type': 'ir.actions.act_window', 'name': _("Re-plan Dates"),
            'res_model': 'freight.replan.wizard', 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new', 'context': {'default_picking_id': self.id},
        }

    def _freight_check_can_replan(self):
        self.ensure_one()
        if not self.is_freight or self.state in ('done', 'cancel') or STAGE_ORDER.index(self.freight_stage) >= IN_TRANSIT:
            raise UserError(_("The dates can only be re-planned before the cargo is in transit."))

    def _freight_eta_for_pickup(self, pickup):
        """The arrival date for a pickup date: the booked carrier's transit time added to it (the same sum as the
        quote's expected arrival). Without a carrier's transit time the old transit stays the same."""
        self.ensure_one()
        quote = self.freight_booked_quote_id.filtered(lambda q: not q.freight_leg_id) or self.freight_selected_quote_id
        if quote and quote.freight_transit_days:
            return pickup + timedelta(days=quote.freight_transit_days + (quote.freight_sales_lead_days or 0))
        if self.freight_eta and self.scheduled_date:
            return self.freight_eta + (pickup - self.scheduled_date)
        return self.freight_eta

    def _freight_dates_link(self):
        """The page where the customer accepts the new dates or asks to cancel."""
        self.ensure_one()
        return self._freight_options_link().replace('/freight/options/', '/freight/dates/', 1)

    def _freight_customer_can_cancel(self):
        """The customer may ask to cancel a confirmed order until the cargo is picked up."""
        self.ensure_one()
        return bool(self.is_freight and self.state not in ('done', 'cancel')
                    and self.freight_stage in ('draft', 'quoting', 'booked', 'confirmed')
                    and self.sudo().freight_sale_id.state == 'sale')

    def action_freight_dates_accept(self):
        """The customer accepts the new dates (from the page in the e-mail)."""
        self.ensure_one()
        picking = self.sudo()
        if picking.freight_dates_confirm != 'pending':
            raise UserError(_("There are no new dates waiting for your answer."))
        picking.write({'freight_dates_confirm': 'accepted', 'freight_dates_confirm_date': fields.Datetime.now()})
        picking.message_post(body=_("The customer accepted the new dates."), subtype_xmlid='mail.mt_note')
        return True

    def action_freight_request_cancellation(self, reason):
        """The customer asks to cancel. Nothing is cancelled: the salesperson is told and decides."""
        self.ensure_one()
        picking = self.sudo()
        reason = (reason or '').strip()
        if not picking._freight_customer_can_cancel():
            raise UserError(_("This shipment can no longer be cancelled online. Please contact us."))
        if picking.freight_cancel_requested:
            raise UserError(_("We already received your request. Our team will contact you."))
        if len(reason) < 3:
            raise UserError(_("Please tell us why you want to cancel."))
        picking.write({'freight_cancel_requested': True, 'freight_cancel_request_reason': reason,
                       'freight_cancel_request_date': fields.Datetime.now()})
        picking.message_post(body=_("The customer asked to cancel: %s", reason), subtype_xmlid='mail.mt_note')
        user = picking.user_id or picking.freight_sale_id.user_id
        if user:
            picking.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                      summary=_("The customer asked to cancel"), note=reason)
        return True

    def _freight_replan(self, pickup, docs_due, reason, note='', ask_customer=True):
        """Move the pickup (and with it the arrival and the legs), keep what was first promised, log it and
        tell the customer."""
        self.ensure_one()
        self._freight_check_can_replan()
        old_pickup, old_eta = self.scheduled_date, self.freight_eta
        vals = {}
        if not self.freight_original_pickup_date:  # only the first time: this is what the customer was promised
            vals.update(freight_original_pickup_date=old_pickup, freight_original_eta=old_eta)
        legs = self.freight_leg_ids
        new_eta = self._freight_eta_for_pickup(pickup)
        delta = pickup - old_pickup if old_pickup else timedelta()
        vals.update(scheduled_date=pickup, freight_delay_reason=reason,
                    freight_delay_days=(pickup - (self.freight_original_pickup_date or old_pickup or pickup)).days)
        if docs_due:
            vals['freight_docs_due_date'] = docs_due
        if ask_customer:  # the customer is asked to accept the new dates (the order itself is not changed)
            vals.update(freight_dates_confirm='pending', freight_dates_confirm_date=False)
        if new_eta and not legs:
            vals['freight_eta'] = new_eta
        self.write(vals)
        for leg in legs:  # the legs move by the same time
            leg_vals = {name: leg[name] + delta for name in ('planned_start', 'planned_end') if leg[name]}
            if leg_vals:
                leg.write(leg_vals)
        self.invalidate_recordset(['freight_eta'])
        fmt = lambda value: format_datetime(self.env, value, dt_format='medium') if value else '—'  # noqa: E731
        reason_label = dict(DELAY_REASONS)[reason]
        body = _("Dates re-planned (%(reason)s). Pickup: %(old_pickup)s → %(new_pickup)s. "
                 "Arrival: %(old_eta)s → %(new_eta)s.", reason=reason_label, old_pickup=fmt(old_pickup),
                 new_pickup=fmt(pickup), old_eta=fmt(old_eta), new_eta=fmt(self.freight_eta))
        if note:
            body += " " + note
        self.message_post(body=body, subtype_xmlid='mail.mt_note')
        template = self.env.ref('freight_management_system.mail_template_freight_replanned')
        if self.owner_id.email:
            template.with_context(freight_delay_text=DELAY_REASON_TEXT[reason]).send_mail(self.id, force_send=False)
        return True

    def _freight_replan_warnings(self):
        """What the person re-planning should know first, in simple words."""
        self.ensure_one()
        warnings = []
        quote = self.freight_booked_quote_id or self.freight_selected_quote_id
        if quote and quote.freight_quote_valid_until and quote.freight_quote_valid_until < fields.Date.context_today(self):
            warnings.append(_("The carrier's price was valid until %s. It may change for the new date.",
                              format_date(self.env, quote.freight_quote_valid_until)))
        return warnings
