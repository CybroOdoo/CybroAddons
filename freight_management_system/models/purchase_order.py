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
from odoo.exceptions import UserError, ValidationError

from .freight_access import check_can_book
from .freight_dg import SHIPMENT_CARGO_TYPES
from .stock_picking import FREIGHT_MODES


class PurchaseOrder(models.Model):
    """A carrier quote is an RFQ sent to the carrier; booking = confirming it.

    On an intermodal shipment a quote belongs to one leg (``freight_leg_id``): each leg
    is priced, booked and billed on its own, and the shipment's cost is the sum of the
    booked quotes of all its legs."""
    _inherit = 'purchase.order'

    freight_shipment_id = fields.Many2one(
        'stock.picking', string="Freight Shipment", index='btree_not_null', copy=False,
        domain=[('is_freight', '=', True)])
    freight_leg_id = fields.Many2one(
        'freight.leg', string="Leg", index='btree_not_null', copy=False, ondelete='set null',
        domain="[('picking_id', '=', freight_shipment_id)]",
        help="The leg of the intermodal shipment this carrier quote is for.")
    freight_is_selected = fields.Boolean(
        compute='_compute_freight_is_selected', string="Selected for the Customer",
        help="This is the carrier quote the customer's price is built from. It is booked when they accept.")
    freight_selection = fields.Selection(
        [('selected', "Selected"), ('booked', "Booked")], compute='_compute_freight_is_selected',
        string="For the Customer", help="Selected: the customer quotation is built from this quote. Booked: confirmed with the carrier.")
    freight_can_book = fields.Boolean(
        compute='_compute_freight_is_selected', string="Can Be Booked",
        help="The customer accepted the quotation (or a manager allowed booking before): the carrier can be booked.")
    freight_route = fields.Char(related='freight_shipment_id.freight_route')
    freight_mode = fields.Selection(related='freight_shipment_id.freight_mode')
    freight_leg_route = fields.Char(related='freight_leg_id.route', string="Leg Route")
    freight_leg_mode = fields.Selection(related='freight_leg_id.mode', string="Leg Mode")
    freight_transit_days = fields.Integer(string="Transit (days)")
    freight_quote_valid_until = fields.Date(
        string="Price Valid Until", copy=False, help="The last day the carrier keeps this price.")
    freight_sales_lead_days = fields.Integer(
        string="Extra Lead Time (days)", copy=False,
        help="Days your sales team adds on top of the carrier's transit time as a safety buffer, "
             "like the security lead time on a purchase. The customer sees the total.")
    freight_lead_time = fields.Integer(
        compute='_compute_freight_lead_time', string="Lead Time (days)",
        help="Carrier transit days plus your extra lead time: what the customer is told.")
    freight_carrier_rating = fields.Float(related='partner_id.freight_rating', string="Rating")
    freight_quote_amount = fields.Monetary(
        string="Quoted Price", compute='_compute_freight_quote_amount', inverse='_inverse_freight_quote_amount',
        groups='account.group_account_invoice,purchase.group_purchase_user,stock.group_stock_user,sales_team.group_sale_salesman_all_leads',
        help="Line-haul price offered by the carrier.")
    # how the quote measures up against what the customer expects (the whole shipment only:
    # the budget and the ETA are for the journey, not for one leg of it)
    freight_expected_eta = fields.Datetime(related='freight_shipment_id.freight_eta', string="Customer ETA")
    freight_quote_arrival = fields.Datetime(
        compute='_compute_freight_quote_fit', compute_sudo=True, string="Est. Arrival",
        help="Pickup date plus the lead time (the carrier's transit days and your extra days).")
    freight_arrival_delay = fields.Integer(
        compute='_compute_freight_quote_fit', compute_sudo=True, string="Days vs ETA",
        help="Days after (positive) or before (negative) the customer's expected arrival.")
    freight_arrival_late = fields.Boolean(compute='_compute_freight_quote_fit', compute_sudo=True)
    freight_amount_company = fields.Monetary(
        compute='_compute_freight_amount_company', store=True, currency_field='freight_company_currency_id',
        string="Price in Company Currency",
        help="The carrier quotes in its own currency; this is the same price in the company currency, "
             "which is what quotes are compared and totalled in.")
    freight_company_currency_id = fields.Many2one(related='company_id.currency_id', string="Company Currency (Freight)")
    freight_rate_missing = fields.Boolean(
        compute='_compute_freight_rate_missing',
        help="The quote is in a currency that has no exchange rate: the conversion would be wrong.")
    freight_budget_currency_id = fields.Many2one(
        related='freight_shipment_id.freight_budget_currency_id', string="Budget Currency")
    freight_customer_budget = fields.Monetary(
        related='freight_shipment_id.freight_customer_budget', currency_field='freight_budget_currency_id',
        string="Customer Budget")
    freight_budget_gap = fields.Monetary(
        compute='_compute_freight_quote_fit', compute_sudo=True, currency_field='freight_budget_currency_id',
        string="Under (+) / Over (−) Budget",
        help="The customer's budget minus the customer price (this quote's cost plus your margin), "
             "in the budget's currency.")
    freight_over_budget = fields.Boolean(compute='_compute_freight_quote_fit', compute_sudo=True)
    freight_surcharge_total = fields.Monetary(
        compute='_compute_freight_surcharge_total', currency_field='freight_budget_currency_id',
        string="Surcharges", help="The shipment's surcharges, added to this offer's customer price.")
    freight_quote_margin_currency_id = fields.Many2one(
        'res.currency', string="Margin Currency", compute='_compute_freight_quote_margin_currency', store=True,
        readonly=False, copy=False,
        help="The currency the margin is typed in. It starts as the budget's currency; the price the "
             "customer sees is converted into the budget's currency.")
    freight_quote_margin = fields.Monetary(
        string="Margin", currency_field='freight_quote_margin_currency_id', copy=False,
        groups='account.group_account_invoice,sales_team.group_sale_salesman',
        help="What you add on top of this carrier's cost, in the margin currency. "
             "Cost plus margin is the price the customer sees on the printed options.")
    freight_quote_margin_budget = fields.Monetary(
        string="Margin (budget currency)", compute='_compute_freight_quote_margin_budget',
        groups='account.group_account_invoice,sales_team.group_sale_salesman', compute_sudo=True,
        currency_field='freight_budget_currency_id')
    freight_customer_price = fields.Monetary(
        compute='_compute_freight_customer_price', compute_sudo=True, currency_field='freight_budget_currency_id',
        string="Customer Price", help="This quote's cost (in the budget's currency) plus your margin and "
                                      "surcharges. Empty until a margin or a surcharge is entered.")
    freight_quote_margin_pct = fields.Float(
        compute='_compute_freight_customer_price', compute_sudo=True, inverse='_inverse_freight_quote_margin_pct',
        string="Margin %", digits=(16, 1), groups='account.group_account_invoice,sales_team.group_sale_salesman',
        help="The margin as a percentage of the carrier cost (markup).")
    freight_quote_tag = fields.Selection(
        [('cheapest', "Cheapest"), ('fastest', "Fastest"), ('top_rated', "Top rated")],
        compute='_compute_freight_quote_tag', string="Pick")

    freight_section = fields.Char(
        compute='_compute_freight_section', string="Covers",
        help="What the quote covers: the whole shipment or one leg. Quotes are grouped by it in the shipment.")
    freight_section_mode = fields.Char(compute='_compute_freight_section', string="Transport Mode")
    freight_section_order = fields.Integer(
        compute='_compute_freight_section_order', store=True,
        help="Sorts the quotes of a shipment by section: the whole shipment first, then the legs in order.")

    @api.depends('freight_leg_id.sequence')
    def _compute_freight_section_order(self):
        for order in self:
            order.freight_section_order = order.freight_leg_id.sequence if order.freight_leg_id else 0

    @api.depends('freight_leg_id.name', 'freight_leg_id.mode', 'freight_leg_id.route',
                 'freight_shipment_id.freight_route', 'freight_shipment_id.freight_mode',
                 'freight_shipment_id.freight_leg_ids.mode')
    def _compute_freight_section(self):
        for order in self:
            shipment = order.freight_shipment_id
            if not shipment:
                order.freight_section = order.freight_section_mode = False
                continue
            order.freight_section, order.freight_section_mode = self._freight_quote_scope_mode(
                shipment, order.freight_leg_id)

    @api.constrains('freight_transit_days', 'freight_sales_lead_days')
    def _check_freight_days(self):
        """Transit and extra lead time are counted in days: never negative."""
        for order in self:
            if (order.freight_transit_days or 0) < 0 or (order.freight_sales_lead_days or 0) < 0:
                raise ValidationError(_("Transit days and extra lead time cannot be negative."))

    @api.constrains('freight_leg_id', 'freight_shipment_id')
    def _check_freight_leg_shipment(self):
        for order in self:
            if order.freight_leg_id and order.freight_leg_id.picking_id != order.freight_shipment_id:
                raise ValidationError(_("The leg of a quote must belong to the quote's shipment."))

    @api.model_create_multi
    def create(self, vals_list):
        # a quote for a leg is a quote of the leg's shipment
        """A quote of a leg belongs to the shipment of that leg."""
        for vals in vals_list:
            if vals.get('freight_leg_id') and not vals.get('freight_shipment_id'):
                vals['freight_shipment_id'] = self.env['freight.leg'].browse(vals['freight_leg_id']).picking_id.id
        return super().create(vals_list)

    @api.depends('freight_shipment_id')
    def _compute_freight_quote_margin_currency(self):
        for order in self:
            shipment = order.freight_shipment_id
            order.freight_quote_margin_currency_id = (
                order.freight_quote_margin_currency_id or shipment.freight_budget_currency_id
                or order.company_id.currency_id)

    def _freight_margin_in_budget(self):
        """The margin in the currency of the customer's budget (what the customer price is added up in)."""
        self.ensure_one()
        order = self.sudo()  # the margin is Accounts' field; the customer price is added up for everyone
        budget = order.freight_budget_currency_id
        margin_currency = order.freight_quote_margin_currency_id or budget
        if not (order.freight_quote_margin and budget):
            return order.freight_quote_margin if not budget else 0.0
        if margin_currency == budget:
            return order.freight_quote_margin
        return margin_currency._convert(order.freight_quote_margin, budget, order.company_id,
                                        (order.date_order or fields.Datetime.now()).date())

    @api.depends('freight_quote_margin', 'freight_quote_margin_currency_id', 'freight_budget_currency_id')
    def _compute_freight_quote_margin_budget(self):
        for order in self:
            order.freight_quote_margin_budget = order._freight_margin_in_budget()

    @api.depends('freight_transit_days', 'freight_sales_lead_days')
    def _compute_freight_lead_time(self):
        for order in self:
            order.freight_lead_time = (order.freight_transit_days or 0) + (order.freight_sales_lead_days or 0)

    @api.depends('freight_leg_id', 'freight_transit_days', 'freight_sales_lead_days', 'amount_untaxed',
                 'currency_id', 'date_order', 'freight_quote_margin', 'freight_quote_margin_currency_id', 'freight_surcharge_total',
                 'freight_shipment_id.scheduled_date', 'freight_shipment_id.freight_eta',
                 'freight_shipment_id.freight_customer_budget', 'freight_shipment_id.freight_budget_currency_id')
    def _compute_freight_quote_fit(self):
        for order in self:
            shipment = order.freight_shipment_id
            arrival = delay = late = False
            gap = over = False
            if shipment and not order.freight_leg_id:
                lead_days = (order.freight_transit_days or 0) + (order.freight_sales_lead_days or 0)
                if order.freight_transit_days and shipment.scheduled_date:
                    arrival = shipment.scheduled_date + timedelta(days=lead_days)
                    if shipment.freight_eta:
                        delay = (arrival.date() - shipment.freight_eta.date()).days
                        late = delay > 0
                budget_currency = shipment.freight_budget_currency_id
                if shipment.freight_customer_budget and order.amount_untaxed and budget_currency:
                    price = order.currency_id._convert(
                        order.amount_untaxed, budget_currency, order.company_id,
                        (order.date_order or fields.Datetime.now()).date())
                    # what the customer would pay: the cost plus your margin (just the cost until a margin is set)
                    gap = shipment.freight_customer_budget - (
                        price + order._freight_margin_in_budget() + order.freight_surcharge_total)
                    over = gap < 0
            order.freight_quote_arrival = arrival
            order.freight_arrival_delay = delay or 0
            order.freight_arrival_late = late
            order.freight_budget_gap = gap or 0.0
            order.freight_over_budget = over

    @api.depends('amount_untaxed', 'currency_id', 'company_id', 'date_order')
    def _compute_freight_amount_company(self):
        for order in self:
            company_currency = order.company_id.currency_id
            order.freight_amount_company = order.currency_id._convert(
                order.amount_untaxed, company_currency, order.company_id,
                (order.date_order or fields.Datetime.now()).date()) if order.currency_id else order.amount_untaxed

    @api.depends('currency_id', 'company_id')
    def _compute_freight_rate_missing(self):
        for order in self:
            order.freight_rate_missing = self.env['stock.picking']._freight_rate_missing(order.currency_id, order.company_id)

    def _freight_cost_in_budget_currency(self):
        """This quote's cost in the currency of the customer's budget (the currency the margin is in)."""
        self.ensure_one()
        currency = self.freight_budget_currency_id
        if not (self.amount_untaxed and currency):
            return 0.0
        return self.currency_id._convert(
            self.amount_untaxed, currency, self.company_id, (self.date_order or fields.Datetime.now()).date())

    freight_pay_now = fields.Monetary(
        compute='_compute_freight_payment', currency_field='freight_budget_currency_id', string="Pay Now")
    freight_pay_delivery = fields.Monetary(
        compute='_compute_freight_payment', currency_field='freight_budget_currency_id', string="Pay on Delivery")

    @api.depends('freight_customer_price', 'freight_shipment_id.freight_payment_option',
                 'freight_shipment_id.freight_advance_percent')
    def _compute_freight_payment(self):
        for order in self:
            shipment = order.freight_shipment_id
            if shipment and order.freight_customer_price:
                order.freight_pay_now, order.freight_pay_delivery = shipment._freight_split_payment(
                    order.freight_customer_price)
            else:
                order.freight_pay_now = order.freight_pay_delivery = 0.0

    @api.depends('freight_leg_id', 'freight_shipment_id.freight_surcharge_total')
    def _compute_freight_surcharge_total(self):
        for order in self:
            # the shipment's surcharges ride on every offer for the whole shipment (not on a leg's quote)
            order.freight_surcharge_total = (
                0.0 if order.freight_leg_id else order.freight_shipment_id.freight_surcharge_total)

    @api.depends('freight_quote_margin', 'freight_quote_margin_currency_id', 'freight_surcharge_total',
                 'amount_untaxed', 'currency_id', 'date_order', 'freight_shipment_id.freight_budget_currency_id')
    def _compute_freight_customer_price(self):
        for order in self:
            price = pct = 0.0
            cost = order._freight_cost_in_budget_currency()
            margin = order._freight_margin_in_budget()
            if (margin or order.freight_surcharge_total) and cost:
                price = cost + margin + order.freight_surcharge_total
                pct = margin / cost * 100
            order.freight_customer_price = price
            order.freight_quote_margin_pct = pct

    def _inverse_freight_quote_margin_pct(self):
        for order in self:
            budget = order.freight_budget_currency_id
            margin_currency = order.freight_quote_margin_currency_id or budget
            margin = order._freight_cost_in_budget_currency() * order.freight_quote_margin_pct / 100
            if budget and margin_currency and margin_currency != budget:
                margin = budget._convert(margin, margin_currency, order.company_id,
                                         (order.date_order or fields.Datetime.now()).date())
            order.freight_quote_margin = margin

    @api.depends('amount_untaxed')
    def _compute_freight_quote_amount(self):
        for order in self:
            order.freight_quote_amount = order.amount_untaxed

    def _inverse_freight_quote_amount(self):
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        for order in self:
            if order.state not in ('draft', 'sent'):
                continue
            lines = order.order_line.filtered(lambda line: line.product_id == line_haul)
            if lines:
                lines[:1].price_unit = order.freight_quote_amount
            else:
                order.order_line = [fields.Command.create({
                    'product_id': line_haul.id,
                    'product_qty': 1,
                    'price_unit': order.freight_quote_amount,
                })]

    @api.depends('freight_shipment_id.freight_quote_ids.amount_untaxed', 'freight_transit_days',
                 'partner_id.freight_rating', 'state')
    def _compute_freight_quote_tag(self):
        self.freight_quote_tag = False
        for shipment in self.freight_shipment_id:
            quotes = shipment.freight_quote_ids.filtered(lambda q: q.state != 'cancel' and q.amount_untaxed > 0)
            # quotes compete with the others for the same leg (or the whole shipment)
            for group in quotes.grouped('freight_leg_id').values():
                if len(group) < 2:
                    continue
                tags = {}
                for tag, key in (('top_rated', lambda q: -q.partner_id.freight_rating),
                                 ('fastest', lambda q: q.freight_transit_days or 999),
                                 ('cheapest', lambda q: q.amount_untaxed)):
                    tags[group.sorted(key)[:1].id] = tag
                for order in self.filtered(lambda o: o in group):
                    order.freight_quote_tag = tags.get(order.id, False)

    @api.model
    def _freight_quote_scope_mode(self, shipment, leg=None):
        """What a quote covers (the whole shipment or one leg) and how it travels (the transport mode;
        for a whole intermodal journey, the modes of its legs in order)."""
        modes = dict(FREIGHT_MODES)
        if leg:
            scope = _("%(leg)s · %(route)s", leg=leg.name, route=leg.route) if leg.route else leg.name
            return scope, modes.get(leg.mode, leg.mode)
        scope = _("Whole shipment · %s", shipment.freight_route) if shipment.freight_route else _("Whole shipment")
        if shipment.freight_leg_ids:
            return scope, _("%(mode)s (%(legs)s)", mode=modes['intermodal'],
                            legs=" → ".join(modes.get(line.mode, line.mode) for line in shipment.freight_leg_ids))
        return scope, modes.get(shipment.freight_mode, shipment.freight_mode or '')

    @api.model
    def _freight_quote_sections(self, shipment, leg=None):
        """The section headers of a quote's order lines, like section lines on a sale order."""
        scope, transport = self._freight_quote_scope_mode(shipment, leg)
        return [scope] + ([_("Transport mode: %s", transport)] if transport else [])

    @api.model
    def _freight_quote_dg_notes(self, shipment):
        """Note lines that tell the carrier what is dangerous: the cargo type and every dangerous line."""
        if shipment.freight_cargo_type not in ('dangerous', 'mixed'):
            return []
        label = dict(SHIPMENT_CARGO_TYPES)[shipment.freight_cargo_type]
        notes = [_("Cargo type: %s. Dangerous goods: the carrier must be approved to carry them.", label)]
        if shipment.freight_cargo_type == 'mixed':
            notes.append(_("Normal cargo: %s", "; ".join(shipment.freight_normal_lines_text())))
        notes += [_("Dangerous goods: %s", text) for text in shipment.freight_dg_lines_text()]
        return notes

    @api.model
    def _freight_quote_values(self, shipment, carrier, leg=None):
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        sections = [fields.Command.create({'display_type': 'line_section', 'name': name, 'product_qty': 0.0,
                                          'sequence': 10 * (i + 1)})
                    for i, name in enumerate(self._freight_quote_sections(shipment, leg))]
        sections += [fields.Command.create({'display_type': 'line_note', 'name': note, 'product_qty': 0.0,
                                           'sequence': 10 * (len(sections) + i + 1)})
                     for i, note in enumerate(self._freight_quote_dg_notes(shipment))]
        return {
            'partner_id': carrier.id,
            'freight_shipment_id': shipment.id,
            'freight_leg_id': leg.id if leg else False,
            'origin': f"{shipment.name} · {leg.name}" if leg else shipment.name,
            'order_line': sections + [fields.Command.create({
                'product_id': line_haul.id,
                'name': f"{line_haul.name} · {(leg.route if leg else shipment.freight_route) or shipment.name}",
                'product_qty': 1,
                'price_unit': 0.0,
                'sequence': 10 * (len(sections) + 1),
            })],
        }

    def _freight_add_quote_sections(self):
        """Give carrier quotes made before the section headers existed the same headers; returns the quotes changed.

        Quotes that already have a section are left alone, so it can be run again. The headers go above
        the existing lines, whatever the state of the quote (a booked quote keeps its price).
        """
        Line = self.env['purchase.order.line']
        changed = self.browse()
        for order in self.filtered('freight_shipment_id'):
            if any(line.display_type == 'line_section' for line in order.order_line):
                continue
            first = min(order.order_line.mapped('sequence'), default=10)
            names = self._freight_quote_sections(order.freight_shipment_id, order.freight_leg_id)
            Line.create([{
                'order_id': order.id, 'display_type': 'line_section', 'name': name, 'product_qty': 0.0,
                # just above the first existing line, in order
                'sequence': first - len(names) + i,
            } for i, name in enumerate(names)])
            changed |= order
        return changed

    @api.depends('freight_shipment_id.freight_selected_quote_id', 'freight_leg_id.selected_quote_id',
                 'freight_shipment_id.freight_sale_id.state', 'freight_shipment_id.freight_book_override',
                 'freight_shipment_id.freight_legacy_flow')
    def _compute_freight_is_selected(self):
        for order in self:
            shipment = order.freight_shipment_id
            order.freight_can_book = bool(shipment) and (shipment._freight_accepted() or shipment.sudo().freight_book_override)
            order.freight_is_selected = bool(order.freight_shipment_id) and (
                order.freight_leg_id.selected_quote_id == order if order.freight_leg_id
                else order.freight_shipment_id.freight_selected_quote_id == order)
            order.freight_selection = (
                'booked' if order.freight_shipment_id and order.state == 'purchase'
                else 'selected' if order.freight_is_selected else False)

    def write(self, vals):
        """The carrier of a freight quote is fixed: its price and terms are that carrier's. To use another carrier,
        ask that carrier for a quote (Choose Carriers) and select it."""
        if 'partner_id' in vals:
            for order in self.filtered('freight_shipment_id'):
                if order.partner_id.id != vals['partner_id']:
                    raise UserError(_(
                        "The carrier of a freight quote cannot be changed: the price belongs to %(carrier)s. "
                        "Cancel this quote and ask another carrier (Choose Carriers) instead.",
                        carrier=order.partner_id.name))
        return super().write(vals)

    def action_freight_open_quote(self):
        """Open the quote's form (the list edits in place, so a click on the row does not open it)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'purchase.order', 'res_id': self.id,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
        }

    def _freight_check_priced(self):
        self.ensure_one()
        if self.amount_untaxed <= 0:
            raise UserError(_("Enter the carrier's price before booking or selecting it."))

    def action_freight_select(self):
        """Offer this quote to the customer: its price is the cost behind the quotation.

        Nothing is confirmed with the carrier and the competing quotes stay open, so another quote can still be
        selected until the customer accepts. The carrier is booked once the customer's order is confirmed."""
        self.ensure_one()
        check_can_book(self.env)
        shipment, leg = self.freight_shipment_id, self.freight_leg_id
        if not shipment:
            raise UserError(_("This quote is not linked to a freight shipment."))
        if self.state in ('cancel', 'done'):
            raise UserError(_("This quote is cancelled: select another one."))
        order = shipment.sudo().freight_sale_id
        if order and order.state not in ('draft', 'sent') and self.state != 'purchase':
            raise UserError(_("The customer already accepted the quotation: book the carrier instead of selecting it."))
        self._freight_check_priced()
        if self.state == 'purchase':  # already booked: it is the selected one by definition
            self.freight_mark_selected()
            return shipment.action_freight_open()
        through = bool(shipment.freight_leg_ids) and not leg
        if through and shipment.freight_leg_ids.quote_ids.filtered(lambda q: q.state == 'purchase'):
            raise UserError(_("Some legs are already booked one by one: select a quote for the other legs, "
                              "or the whole shipment cannot go to a single carrier any more."))
        previous = self._freight_price_before_change()
        self.freight_mark_selected()
        shipment._freight_refresh_quote_price(previous)
        shipment.message_post(body=_("Carrier quote selected for the customer: %(carrier)s%(leg)s.",
                                     carrier=self.partner_id.name, leg=f" ({leg.name})" if leg else ""),
                              subtype_xmlid='mail.mt_note')
        shipment._freight_auto_quote()
        return shipment.action_freight_open()

    def _freight_price_before_change(self):
        """The line-haul price the customer quotation has now (None until a rate is selected)."""
        self.ensure_one()
        shipment = self.freight_shipment_id
        order = shipment.sudo().freight_sale_id
        if not order or not shipment.freight_fully_selected:
            return None
        return shipment._freight_line_haul_price(order.currency_id)

    def freight_mark_selected(self):
        """Record this quote as the selected one of its leg, or of the whole shipment."""
        self.ensure_one()
        shipment, leg = self.freight_shipment_id.sudo(), self.freight_leg_id.sudo()
        if leg:
            # one quote per leg; it replaces a whole-shipment selection
            leg.selected_quote_id = self
            shipment.freight_selected_quote_id = False
        else:
            shipment.freight_selected_quote_id = self
            shipment.freight_leg_ids.selected_quote_id = False

    def action_freight_book(self):
        """Book this carrier: confirm the quote, cancel the competing ones (of the same leg).

        The customer must have accepted the quotation first (their order is confirmed), unless a Stock Manager
        allowed booking before acceptance with a reason."""
        self.ensure_one()
        check_can_book(self.env)
        shipment = self.freight_shipment_id
        leg = self.freight_leg_id
        if not shipment:
            raise UserError(_("This quote is not linked to a freight shipment."))
        if self.state in ('draft', 'sent') and not shipment._freight_accepted() and not shipment.sudo().freight_book_override:
            raise UserError(_("The customer has not accepted the quotation yet: the carrier is booked once their "
                              "order is confirmed. Select this quote for the customer now, or ask a Stock Manager "
                              "to allow booking before the acceptance."))
        if leg.booked_quote_id and leg.booked_quote_id != self:
            raise UserError(_("%s is already booked with %s.", leg.name, leg.booked_quote_id.partner_id.name))
        through = bool(shipment.freight_leg_ids) and not leg
        if through and shipment.freight_leg_ids.quote_ids.filtered(lambda q: q.state == 'purchase'):
            raise UserError(_("Some legs are already booked one by one: finish booking the other legs, "
                              "or the whole shipment cannot go to a single carrier any more."))
        shipment._freight_check_cargo()
        if hasattr(shipment, '_freight_check_countries_for_booking'):  # added by freight_documents
            shipment._freight_check_countries_for_booking()
        self._freight_check_priced()
        if self.state in ('draft', 'sent'):
            self.button_confirm()
            self._freight_notify_carrier('freight_management_system.mail_template_freight_booked')
        previous = self._freight_price_before_change()
        self.freight_mark_selected()  # what was booked is what the customer's price stands on
        if through:
            # one carrier takes every leg: the other offers, whole or by leg, are off
            (shipment.freight_quote_ids - self).filtered(lambda q: q.state in ('draft', 'sent')).button_cancel()
            for each in shipment.freight_leg_ids.filtered(lambda line: line.stage != 'delivered'):
                each.write({
                    'carrier_id': self.partner_id.id,
                    'stage': 'booked' if each.stage in ('draft', 'quoting') else each.stage,
                })
        else:
            (shipment.freight_quote_ids.filtered(lambda q: q.freight_leg_id == leg) - self).filtered(
                lambda q: q.state in ('draft', 'sent')).button_cancel()
            if leg:
                # the shipment's carrier and stage follow its legs
                leg.write({
                    'carrier_id': self.partner_id.id,
                    'stage': 'booked' if leg.stage in ('draft', 'quoting') else leg.stage,
                })
            else:
                shipment.write({
                    'freight_carrier_id': self.partner_id.id,
                    'freight_stage': 'booked' if shipment.freight_stage in ('draft', 'quoting') else shipment.freight_stage,
                })
        if shipment.freight_sale_id and shipment.freight_sale_id.state in ('draft', 'sent') \
                and shipment.freight_fully_booked:
            shipment._freight_refresh_quote_price(previous)
        return shipment.action_freight_open()

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.freight_shipment_id:
            vals['freight_shipment_id'] = self.freight_shipment_id.id
        return vals
