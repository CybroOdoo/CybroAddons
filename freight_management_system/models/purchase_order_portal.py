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

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount, format_datetime
from odoo.tools.binary import BinaryBytes

from .stock_picking import STAGE_ORDER

# what the carrier reports, in order (the booking is confirmed by the carrier first)
CARRIER_STAGES = ['confirmed', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered']
CARRIER_DOCS = {
    'bol': ('freight_bol_file', 'freight_bol_filename'),
    'awb': ('freight_awb_file', 'freight_awb_filename'),
    'pod': ('freight_pod_file', 'freight_pod_filename'),
}
MAX_UPLOAD = 15 * 1024 * 1024  # bytes


class PurchaseOrder(models.Model):
    """What a carrier may do on its quote from the portal: price, decline, report status, bill."""
    _inherit = 'purchase.order'

    freight_quote_submitted = fields.Datetime(
        string="Quoted Online", copy=False, readonly=True,
        help="When the carrier sent this price through the carrier portal.")
    freight_carrier_note = fields.Text(string="Carrier Note", copy=False,
                                       help="Conditions or remarks the carrier sent with the price.")
    freight_job_delivered = fields.Boolean(
        compute='_compute_freight_job_delivered', store=True,
        help="The load of this job (its leg, or the whole shipment) has been delivered.")

    @api.depends('freight_leg_id.stage', 'freight_shipment_id.freight_stage')
    def _compute_freight_job_delivered(self):
        for order in self:
            order.freight_job_delivered = order._freight_portal_stage() == 'delivered'

    def _freight_portal_stage(self):
        """Stage of what this job carries: its leg on an intermodal shipment, else the shipment."""
        self.ensure_one()
        return self.freight_leg_id.stage if self.freight_leg_id else self.freight_shipment_id.freight_stage

    def _compute_access_url(self):
        super()._compute_access_url()
        for order in self.filtered('freight_shipment_id'):
            order.access_url = f'/my/freight/job/{order.id}'

    # ------------------------------------------------------------------
    # state of the job, as the carrier sees it
    # ------------------------------------------------------------------
    def _freight_portal_status(self):
        """One of: open (price wanted), quoted (price sent), booked, done, lost."""
        self.ensure_one()
        if self.state == 'cancel':
            return 'lost'
        if self.state in ('draft', 'sent'):
            return 'quoted' if self.freight_quote_submitted else 'open'
        if self._freight_portal_stage() == 'delivered':
            return 'done'
        return 'booked'

    def _freight_portal_next_stages(self):
        """Statuses the carrier may report next (the next one, or straight to delivered from transit)."""
        self.ensure_one()
        shipment = self.freight_shipment_id
        if self._freight_portal_status() != 'booked' or shipment.state == 'cancel':
            return []
        stage = self._freight_portal_stage()
        current = STAGE_ORDER.index(stage)
        nxt = [s for s in CARRIER_STAGES if STAGE_ORDER.index(s) == current + 1]
        if stage == 'in_transit':
            nxt.append('delivered')
        leg = self.freight_leg_id
        if leg:
            # only the last leg goes out for delivery, and a leg starts once the one before has arrived
            is_last = leg == shipment.freight_leg_ids[-1:]
            nxt = [s for s in nxt if is_last or s != 'out_for_delivery']
            if leg._previous_legs_pending():
                nxt = [s for s in nxt if STAGE_ORDER.index(s) < STAGE_ORDER.index('picked_up')]
        return nxt

    def _freight_portal_can_bill(self):
        self.ensure_one()
        if self._freight_portal_status() not in ('booked', 'done'):
            return False
        return not self._freight_portal_bills()

    def _freight_portal_bills(self):
        self.ensure_one()
        if self.freight_leg_id:
            # several legs may go to the same carrier: a bill belongs to the leg it was made from
            return self.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel')
        return self.freight_shipment_id.freight_invoice_ids.filtered(
            lambda m: m.move_type == 'in_invoice' and m.state != 'cancel' and m.partner_id.commercial_partner_id
            == self.partner_id.commercial_partner_id)

    # ------------------------------------------------------------------
    # carrier actions (called sudo from the portal controller)
    # ------------------------------------------------------------------
    def _freight_portal_log(self, author, body, shipment_too=True):
        """Log what the carrier did on the job and on the shipment (visible in the console log)."""
        self.ensure_one()
        self.message_post(body=body, author_id=author.id, message_type='comment', subtype_xmlid='mail.mt_note')
        if shipment_too:
            self.freight_shipment_id.message_post(
                body=Markup("%s · %s") % (self.partner_id.commercial_partner_id.name, body),
                author_id=author.id, message_type='comment', subtype_xmlid='mail.mt_note')

    def freight_portal_submit_quote(self, amount, transit_days, note, author):
        """The carrier sends its price, transit days and a note on an open request."""
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(_("This request is closed; the price can no longer change."))
        if self._freight_portal_stage() not in ('draft', 'quoting'):
            raise UserError(_("This load has already been booked."))
        amount = self._freight_portal_float(amount)
        if amount <= 0:
            raise UserError(_("Enter your price for this load."))
        transit = int(self._freight_portal_float(transit_days))
        self.write({
            'freight_quote_amount': amount,
            'freight_transit_days': transit,
            'freight_carrier_note': (note or '').strip() or False,
            'freight_quote_submitted': fields.Datetime.now(),
            'state': 'sent' if self.state == 'draft' else self.state,
        })
        body = _("Quoted %(price)s, %(days)s day(s) in transit.",
                 price=format_amount(self.env, amount, self.currency_id), days=transit or '?')
        if self.freight_carrier_note:
            body += Markup("<br/>") + self.freight_carrier_note
        self._freight_portal_log(author, body)

    def freight_portal_decline(self, reason, author):
        """The carrier declines the request: the quote is cancelled and the reason noted."""
        self.ensure_one()
        if self.state not in ('draft', 'sent'):
            raise UserError(_("This request is closed."))
        self.button_cancel()
        body = _("Declined the load.")
        if reason and reason.strip():
            body += Markup("<br/>") + reason.strip()
        self._freight_portal_log(author, body)

    def freight_portal_set_stage(self, stage, author):
        """The carrier reports a new stage of the load; the shipment follows."""
        self.ensure_one()
        if stage not in self._freight_portal_next_stages():
            raise UserError(_("This status can't be reported now. Refresh the page to see the latest status."))
        shipment = self.freight_shipment_id
        leg = self.freight_leg_id
        if stage == 'delivered' and not shipment.move_ids:
            raise UserError(_("The load has no cargo lines; contact us before marking it delivered."))
        if STAGE_ORDER.index(stage) >= STAGE_ORDER.index('in_transit') and not shipment.freight_legacy_flow:
            # the carrier issues the transport document: ask for it here, on this page, before the load moves
            kind = self._freight_portal_transport_kind()
            if not shipment.sudo()[CARRIER_DOCS[kind][0]]:
                raise UserError(_("Please upload the %s on this page first, then report that the load is in transit.",
                                  self._freight_portal_doc_label(kind).lower()))
        # a carrier only reports what already happened on the road: our customs paperwork does not hold it back
        if leg:
            leg.with_context(freight_carrier_report=True).action_set_stage(stage)  # the shipment follows its legs
        else:
            # a whole-shipment carrier moves the leg the cargo is on
            shipment.with_context(freight_carrier_report=True)._freight_set_stage(stage)
        label = dict(shipment._fields['freight_stage']._description_selection(self.env))[stage]
        self._freight_portal_log(author, _("Status: %s", label), shipment_too=False)
        shipment.message_post(
            body=_("%(carrier)s reported%(leg)s: %(status)s", carrier=self.partner_id.commercial_partner_id.name,
                   leg=f" ({leg.name})" if leg else "", status=label),
            author_id=author.id, message_type='comment', subtype_xmlid='mail.mt_note')

    def freight_portal_update_tracking(self, eta, tracking_ref, author):
        """The carrier updates the expected arrival and the tracking number while the load moves."""
        self.ensure_one()
        if self._freight_portal_status() != 'booked':
            raise UserError(_("Tracking can only change while the load is moving."))
        shipment = self.freight_shipment_id
        # on an intermodal shipment the carrier reports on its own leg, not on the whole shipment
        target = self.freight_leg_id or shipment
        eta_field, ref_field, label = (('planned_end', 'tracking_ref', target.ref_label) if self.freight_leg_id
                                       else ('freight_eta', 'freight_tracking_ref', shipment.freight_ref_label))
        vals = {}
        if eta:
            vals[eta_field] = fields.Datetime.to_datetime(eta.replace('T', ' ') + (':00' if len(eta) == 16 else ''))
        if tracking_ref is not None and (tracking_ref or '').strip() != (target[ref_field] or ''):
            vals[ref_field] = (tracking_ref or '').strip() or False
        if not vals:
            return
        target.write(vals)
        parts = []
        if eta_field in vals:
            parts.append(_("ETA %s", format_datetime(self.env, target[eta_field], dt_format='short')))
        if ref_field in vals:
            parts.append(_("%(label)s %(ref)s", label=label, ref=target[ref_field] or '—'))
        if self.freight_leg_id:
            parts.insert(0, self.freight_leg_id.name)
        self._freight_portal_log(author, " · ".join(parts))

    def _freight_portal_mode(self):
        """The mode this carrier moves the load by: its leg's, or the shipment's (the leg the cargo is on)."""
        self.ensure_one()
        shipment = self.freight_shipment_id
        if self.freight_leg_id:
            return self.freight_leg_id.mode
        if shipment.freight_leg_ids:
            return (shipment._freight_current_leg() or shipment.freight_leg_ids[:1]).mode
        return shipment.freight_mode

    def _freight_portal_transport_kind(self):
        """The transport document this carrier issues: the air waybill for a flight, else the bill of lading."""
        self.ensure_one()
        return 'awb' if self._freight_portal_mode() == 'air' else 'bol'

    def _freight_portal_doc_label(self, kind):
        """Return the carrier-facing document label for the job's transport mode."""
        self.ensure_one()
        if kind == 'awb':
            return _("Air waybill")
        if kind == 'bol':
            mode = self._freight_portal_mode()
            if mode in ('ftl', 'ltl'):
                return _("Lorry Receipt / Bill of lading")
            if mode == 'rail':
                return _("Rail waybill")
            if mode == 'last_mile':
                return _("Courier receipt")
            return _("Bill of lading")
        if kind == 'pod':
            return _("Proof of delivery")
        return kind.upper()

    def freight_portal_upload(self, kind, filename, data, author):
        """data: raw bytes of the uploaded file."""
        self.ensure_one()
        if kind not in CARRIER_DOCS:
            raise UserError(_("Unknown document."))
        if self._freight_portal_status() not in ('booked', 'done'):
            raise UserError(_("Documents can be uploaded once the load is booked with you."))
        if not data:
            raise UserError(_("Choose a file to upload."))
        if len(data) > MAX_UPLOAD:
            raise UserError(_("The file is too large (15 MB at most)."))
        self.freight_shipment_id._freight_validate_raw_upload(filename, data)
        ffile, fname = CARRIER_DOCS[kind]
        self.freight_shipment_id.write({ffile: BinaryBytes(data, filename=filename or ''), fname: filename or kind.upper()})
        label = self._freight_portal_doc_label(kind)
        self._freight_portal_log(author, _("Uploaded the %(doc)s (%(file)s).", doc=label.lower(), file=filename or ''))

    def freight_portal_submit_bill(self, amount, reference, filename, data, author):
        """Record the carrier's invoice as a draft vendor bill; the accounting team posts it."""
        self.ensure_one()
        if not self._freight_portal_can_bill():
            raise UserError(_("A bill can be sent once per booked load."))
        amount = self._freight_portal_float(amount)
        if amount <= 0:
            raise UserError(_("Enter the amount of your invoice, before tax."))
        if not (reference or '').strip():
            raise UserError(_("Enter your invoice number."))
        shipment = self.freight_shipment_id
        self.env['stock.picking'].freight_console_carrier_bill(shipment.id, amount, quote_id=self.id)
        bill = self._freight_portal_bills()[:1]
        if not bill:
            raise UserError(_("The bill could not be created; contact us."))
        bill.ref = reference.strip()
        if data:
            attachment = self.env['ir.attachment'].create({
                'name': filename or f"{reference}.pdf", 'raw': data,
                'res_model': 'account.move', 'res_id': bill.id,
            })
            bill.message_post(body=_("Invoice sent by the carrier through the portal."),
                              attachment_ids=attachment.ids, author_id=author.id,
                              message_type='comment', subtype_xmlid='mail.mt_note')
        self._freight_portal_log(author, _("Sent invoice %(ref)s for %(amount)s.", ref=bill.ref,
                                           amount=format_amount(self.env, amount, self.currency_id)))

    @api.model
    def _freight_portal_float(self, value):
        try:
            return float(str(value or 0).replace(',', '').strip() or 0)
        except ValueError:
            raise UserError(_("'%s' is not a valid number.", value)) from None

    # ------------------------------------------------------------------
    # carrier e-mails (quote request, booking)
    # ------------------------------------------------------------------
    def _freight_notify_carrier(self, template_xmlid):
        """Mail the carrier a link to its job page (only carriers with an e-mail address)."""
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template:
            return
        for order in self.filtered(lambda o: o.partner_id.email):
            order.with_context(mark_rfq_as_sent=order.state == 'draft').message_post_with_source(
                template, subtype_xmlid='mail.mt_comment')
