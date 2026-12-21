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
import base64
import uuid
from datetime import timedelta
from types import SimpleNamespace

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import consteq

from .stock_picking import CUSTOMER_DOCS, CUSTOMS_REVIEWED, TRACKING_DOCS


class StockPicking(models.Model):
    """The public options page: the link, the options offered and the customer's choice."""
    _inherit = 'stock.picking'

    freight_options_token = fields.Char(copy=False, index=True, groups='stock.group_stock_user')
    freight_chosen_quote_id = fields.Many2one(
        'purchase.order', string="Option Chosen by Customer", copy=False, tracking=True, ondelete='set null',
        help="The option the customer picked on the shipping options page.")
    freight_chosen_option = fields.Char(
        string="Option Key Chosen", copy=False, help="'q<id>' for a carrier quote, 'legs...' for a carrier on each leg.")
    freight_options_choice_date = fields.Datetime(string="Chosen On", copy=False)
    freight_options_choice_by = fields.Char(string="Chosen By", copy=False)
    freight_options_choice_note = fields.Text(string="Customer's Note", copy=False)

    # ------------------------------------------------------------------
    # the link
    # ------------------------------------------------------------------
    def _freight_options_link(self):
        """The public page where the customer sees the options and picks one (the token is made on first use)."""
        self.ensure_one()
        picking = self.sudo()
        if not picking.freight_options_token:
            picking.freight_options_token = uuid.uuid4().hex
        return f"{picking.get_base_url()}/freight/options/{picking.id}/{picking.freight_options_token}"

    def _freight_options_check_token(self, token):
        self.ensure_one()
        stored = self.sudo().freight_options_token
        return bool(stored and token and consteq(stored, token))

    def action_freight_reset_options_link(self):
        """A new link: the one already sent stops working."""
        for picking in self:
            picking.freight_options_token = uuid.uuid4().hex
        return True

    # ------------------------------------------------------------------
    # what the page shows
    # ------------------------------------------------------------------
    def _freight_option_cards(self):
        """What the customer can choose from, cheapest first: each whole-shipment carrier quote, and, on an
        intermodal shipment, the combination of a carrier on every leg (priced as the legs plus margins).
        Cards carry the names the page, the e-mail and the printed sheet already read from a quote."""
        self.ensure_one()
        legs = self.freight_leg_ids
        leg_quotes = legs.quote_ids
        through_booked = self.freight_quote_ids.filtered(lambda q: not q.freight_leg_id and q.state == 'purchase')
        legs_booked = leg_quotes.filtered(lambda q: q.state == 'purchase')
        cards = []
        if not legs_booked:
            for q in self._freight_customer_options():
                cards.append(SimpleNamespace(
                    key=f'q{q.id}', quotes=q, summary='', freight_lead_time=q.freight_lead_time,
                    freight_customer_price=q.freight_customer_price, freight_pay_now=q.freight_pay_now,
                    freight_pay_delivery=q.freight_pay_delivery, freight_surcharge_total=q.freight_surcharge_total,
                    freight_budget_currency_id=q.freight_budget_currency_id,
                    freight_quote_arrival=q.freight_quote_arrival, lowest=False, fastest=False))
        if legs and not through_booked:
            cards.extend(self._freight_leg_option_cards())
        cards.sort(key=lambda c: (c.freight_customer_price, c.freight_lead_time or 999))
        if len(cards) > 1:
            cards[0].lowest = True
            lead = min(c.freight_lead_time for c in cards if c.freight_lead_time) if any(
                c.freight_lead_time for c in cards) else 0
            for c in cards:
                c.fastest = bool(lead and c.freight_lead_time == lead)
        return cards

    # how a carrier is picked for every leg: each way of picking is one option offered to the customer
    _FREIGHT_LEG_STRATEGIES = (
        # key, what the customer reads, sort of the open quotes of a leg (best first)
        ('legs', "lowest price",
         lambda q: (q.freight_amount_company, q.freight_transit_days or 999)),
        ('legs_fast', "fastest",
         lambda q: (q.freight_transit_days or 999, q.freight_amount_company)),
        ('legs_rated', "best rated carriers",
         lambda q: (-(q.partner_id.freight_rating or 0.0), q.freight_amount_company)),
    )

    def _freight_leg_option_cards(self):
        """The options "a carrier for each leg": the booked quote of a leg, else its pick by price, by speed
        and by carrier rating. Ways of picking that end up with the same carriers are one option, so the
        customer only chooses when the options really differ."""
        self.ensure_one()
        budget = self.freight_budget_currency_id
        if not budget:
            return []
        cards, seen = [], {}
        for key, label, sort_key in self._FREIGHT_LEG_STRATEGIES:
            picks = self.env['purchase.order']
            for leg in self.freight_leg_ids:
                open_quotes = leg.quote_ids.filtered(lambda q: q.state in ('draft', 'sent') and q.amount_untaxed > 0)
                pick = leg.quote_ids.filtered(lambda q: q.state == 'purchase')[:1] or open_quotes.sorted(sort_key)[:1]
                if not pick:
                    return []  # a leg without a price: no complete journey to offer
                picks |= pick
            if picks.ids and tuple(sorted(picks.ids)) in seen:
                continue
            seen[tuple(sorted(picks.ids))] = key
            card = self._freight_leg_card(key, label, picks, budget)
            if card:
                cards.append(card)
        if len(cards) == 1:
            cards[0].summary = _("A carrier for each of the %s legs", len(self.freight_leg_ids))
        return cards

    def _freight_leg_card(self, key, label, picks, budget):
        margin = sum(q._freight_margin_in_budget() for q in picks)
        surcharges = self.freight_surcharge_total
        if not (margin or surcharges):
            return None
        price = sum(q._freight_cost_in_budget_currency() for q in picks) + margin + surcharges
        lead = sum((q.freight_transit_days or 0) + (q.freight_sales_lead_days or 0) for q in picks)
        transit = sum(q.freight_transit_days or 0 for q in picks)
        arrival = self.scheduled_date + timedelta(days=lead) if (transit and self.scheduled_date) else False
        now, later = self._freight_split_payment(price)
        return SimpleNamespace(
            key=key, quotes=picks,
            summary=_("A carrier for each of the %(legs)s legs · %(how)s", legs=len(picks), how=label),
            freight_lead_time=lead, freight_customer_price=price, freight_pay_now=now, freight_pay_delivery=later,
            freight_surcharge_total=surcharges, freight_budget_currency_id=budget,
            freight_quote_arrival=arrival, lowest=False, fastest=False)

    def _freight_chosen_quotes(self):
        """The quotes of the option the customer picked on the page."""
        self.ensure_one()
        key = self.freight_chosen_option or (f'q{self.freight_chosen_quote_id.id}' if self.freight_chosen_quote_id else '')
        card = next((c for c in self._freight_option_cards() if c.key == key), None)
        return card.quotes if card else self.env['purchase.order']

    def _freight_options_page_state(self):
        """'open' while the customer can choose, 'confirmed' once a carrier is booked or the order is confirmed,
        'closed' when the shipment is cancelled or there is nothing to choose from."""
        self.ensure_one()
        if self.state == 'cancel':
            return 'closed'
        if self.freight_booked_quote_id or self.freight_leg_ids.quote_ids.filtered(lambda q: q.state == 'purchase') \
                or (self.freight_sale_id and self.freight_sale_id.state in ('sale', 'done')):
            return 'confirmed'
        return 'open' if self._freight_option_cards() else 'closed'

    # ------------------------------------------------------------------
    # the customer's answer
    # ------------------------------------------------------------------
    def action_freight_customer_choose(self, option_key, name='', note=''):
        """Record the option the customer chose on the page, and tell the salesperson."""
        self.ensure_one()
        picking = self.sudo()
        if picking._freight_options_page_state() != 'open':
            raise UserError(_("These options are no longer open for a choice."))
        key = str(option_key or '')
        if key.isdigit():  # an older link posts the quote id
            key = f'q{key}'
        cards = picking._freight_option_cards()
        card = next((c for c in cards if c.key == key), None)
        if not card:
            raise UserError(_("Choose one of the options on the page."))
        letter = chr(65 + cards.index(card))
        name = (name or '').strip()[:120]
        note = (note or '').strip()[:1000]
        picking.write({
            'freight_chosen_option': card.key,
            'freight_chosen_quote_id': card.quotes.id if len(card.quotes) == 1 else False,
            'freight_options_choice_date': fields.Datetime.now(),
            'freight_options_choice_by': name or picking.owner_id.name or False,
            'freight_options_choice_note': note or False,
        })
        lead_days = card.freight_lead_time
        body = _(
            "%(who)s chose Option %(letter)s: %(price)s%(days)s on the options page.%(note)s",
            who=name or picking.owner_id.name or _("The customer"), letter=letter,
            price=card.freight_budget_currency_id.format(card.freight_customer_price),
            days=_(" in %s day(s)", lead_days) if lead_days else '',
            note=_(" Note: %s", note) if note else '')
        user = picking.user_id
        picking.message_post(body=body, subtype_xmlid='mail.mt_comment',
                             partner_ids=user.partner_id.ids if user else [])
        if user:
            picking.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                      summary=_("Customer chose Option %s: book the carrier", letter))
        return card.quotes[:1].id

    # ------------------------------------------------------------------
    # the documents page: the customer uploads what we asked for
    # ------------------------------------------------------------------
    def _freight_docs_link(self):
        """The public page where the customer uploads the required documents."""
        self.ensure_one()
        return self._freight_options_link().replace('/freight/options/', '/freight/docs/', 1)

    def _freight_portal_docs(self):
        """What the documents page lists: every required paper with its status and, when it was not accepted,
        the reason we gave."""
        self.ensure_one()
        rows = [{
            'kind': row['kind'], 'label': row['label'], 'description': row['description'],
            'status': row['status'], 'reason': row['reason'],
            'filename': row['filename'] or self._freight_checklist_doc_filename(row['kind']),
            'locked': row['status'] == 'verified',
        } for row in self._freight_customer_docs()]
        # the packaging certificates are reviewed like the other papers (the paper's decision is mirrored in the check);
        # the container packing certificate only exists for dangerous goods by sea
        checks = {c.kind: c for c in self.freight_customer_doc_check_ids}
        for kind, field, label in (('dgun', 'freight_dgun', _("UN Packaging Certificate")),
                                   ('dgpack', 'freight_dgpack', _("Container Packing Certificate"))):
            if not self.freight_is_hazardous or self[f'{field}_status'] == 'na':
                continue
            has_file = bool(self[f'{field}_file'])
            check = checks.get(kind)
            status = (check.state if check else 'pending') if has_file else 'not_uploaded'
            rows.append({'kind': kind, 'label': str(label), 'description': '', 'status': status,
                         'reason': (check.reason or '') if check and status == 'rejected' else '',
                         'filename': self[f'{field}_filename'] or '', 'locked': status == 'verified'})
        return rows

    def _freight_checklist_doc_filename(self, kind):
        """The name of the file kept for a paper that has no field of its own ('' when none was sent)."""
        self.ensure_one()
        attachment = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'stock.picking'), ('res_id', '=', self.id),
            ('description', '=', f'freight_doc:{kind}')], order='id desc', limit=1)
        return attachment.name or ''

    def _freight_store_checklist_doc(self, kind, filename, data):
        """Keep the file of a paper that has no field of its own as an attachment, and ask for its verification."""
        self.ensure_one()
        tag = f'freight_doc:{kind}'
        self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'stock.picking'), ('res_id', '=', self.id), ('description', '=', tag)]).unlink()
        self.env['ir.attachment'].sudo().create({
            'name': filename, 'raw': base64.b64decode(data), 'res_model': 'stock.picking', 'res_id': self.id, 'description': tag})
        Check = self.env['freight.document.check'].sudo()
        vals = {'state': 'pending', 'reason': False, 'user_id': False, 'date': False}
        check = Check.search([('picking_id', '=', self.id), ('kind', '=', kind)], limit=1)
        if check:
            check.write(vals)
        else:
            Check.create(dict(vals, picking_id=self.id, kind=kind))

    def action_freight_customer_upload(self, kind, filename, data):
        """A document uploaded on the documents page: stored, back to 'to verify', the reviewer told."""
        self.ensure_one()
        picking = self.sudo()
        if picking.state == 'cancel':
            raise UserError(_("This shipment is cancelled."))
        rows = {row['kind']: row for row in picking._freight_portal_docs()}
        if kind not in rows:
            raise UserError(_("This document is not needed for your shipment."))
        if rows[kind]['locked']:
            raise UserError(_("%s was already accepted.", rows[kind]['label']))
        picking._freight_validate_upload(filename, data)
        if kind in CUSTOMER_DOCS:
            picking.write({CUSTOMER_DOCS[kind]['file']: data, CUSTOMER_DOCS[kind]['filename']: filename})
        elif TRACKING_DOCS.get(kind, {}).get('file'):  # bill of lading, customs declarations
            info = TRACKING_DOCS[kind]
            picking.write({info['file']: data, info['filename']: filename})
        elif f'freight_{kind}_file' in picking._fields:  # the dangerous goods packaging certificates
            picking.write({f'freight_{kind}_file': data, f'freight_{kind}_filename': filename})
        else:
            # a checklist paper without a field of its own (air waybill, certificate of origin...): the file is kept
            # as an attachment of the shipment and the paper goes to 'to verify'
            picking._freight_store_checklist_doc(kind, filename, data)
        label = rows[kind]['label']
        user = picking.user_id
        picking.message_post(
            body=_("%(who)s uploaded %(doc)s on the documents page: %(file)s",
                   who=picking.owner_id.name or _("The customer"), doc=label, file=filename),
            subtype_xmlid='mail.mt_comment', partner_ids=user.partner_id.ids if user else [])
        if user and (kind in CUSTOMER_DOCS or kind in CUSTOMS_REVIEWED):
            picking.activity_schedule('mail.mail_activity_data_todo', user_id=user.id,
                                      summary=_("Verify %s uploaded by the customer", label))
        return True

    def action_freight_customer_declare(self, signer, cert, cert_expiry, declaration_date):
        """The signer details of the dangerous goods declaration, typed on the documents page."""
        self.ensure_one()
        picking = self.sudo()
        if not picking.freight_is_hazardous:
            raise UserError(_("This shipment has no dangerous goods."))
        signer, cert = (signer or '').strip()[:120], (cert or '').strip()[:120]
        expiry, signed = fields.Date.to_date(cert_expiry) or False, fields.Date.to_date(declaration_date) or False
        if not (signer and cert and expiry and signed):
            raise UserError(_("Enter the signer, the training certificate, its expiry date and the declaration date."))
        if expiry < signed:
            raise UserError(_("The training certificate had expired when the declaration was signed: send a valid one."))
        picking.write({
            'freight_dg_signer': signer, 'freight_dg_signer_cert': cert,
            'freight_dg_signer_cert_expiry': expiry, 'freight_dg_declaration_date': signed,
        })
        picking.message_post(body=_("%s filled in the dangerous goods declaration details on the documents page.",
                                    picking.owner_id.name or _("The customer")), subtype_xmlid='mail.mt_comment')
        return True
