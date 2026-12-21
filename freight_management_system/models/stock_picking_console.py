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
import math
from datetime import datetime, time, timedelta

import pytz

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty
from odoo.tools.mail import html_to_inner_content

from .freight_access import (
    GROUP_DOCUMENTATION,
    GROUP_HEAD,
    GROUP_STOCK_MANAGER,
    can_maintain_carrier_dg,
    can_see_cost,
    can_verify_any_document,
    has_group,
    is_finance,
    secret,
    secret_sum,
)
from .stock_picking import CLEARANCE_PORT_TYPES
from .freight_dg import DG_MANAGER_GROUP, SHIPMENT_CARGO_TYPES
from .freight_leg import LEG_MODES
from .stock_picking import (
    ACTIVE_STAGES,
    CUSTOMER_DOCS,
    CUSTOMS_REVIEWED,
    DOC_FIELDS,
    FREIGHT_MODES,
    FREIGHT_STAGES,
    MOVING_STAGES,
    STAGE_ORDER,
    TRACKING_DOCS,
)

LIST_FILTERS = {
    'all': [],
    'planning': [('freight_stage', 'in', ('draft', 'quoting'))],
    'booked': [('freight_stage', 'in', ('booked', 'confirmed'))],
    'moving': [('freight_stage', 'in', MOVING_STAGES)],
    'delivered': [('freight_stage', '=', 'delivered')],
    'late': [('freight_is_late', '=', True)],
}


class StockPicking(models.Model):
    """The Freight Operations console: every call the OWL screen makes to read and change a shipment."""
    _inherit = 'stock.picking'

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @api.model
    def _console_partner(self, partner):
        if not partner:
            return False
        return {'id': partner.id, 'name': partner.name or partner.display_name, 'city': partner.city or '',
                'display_name': partner.display_name, 'email': partner.email or '', 'phone': partner.phone or '',
                'street': partner.street or '', 'street2': partner.street2 or '', 'zip': partner.zip or '',
                'country_id': partner.country_id.id or False,
                'currency_id': partner.property_purchase_currency_id.id or partner.country_id.currency_id.id or False}

    @api.model
    def _console_dt(self, value):
        return fields.Datetime.to_string(value) if value else False

    @api.model
    def _console_parse_dt(self, value):
        return fields.Datetime.to_datetime(value) if value else False

    @api.model
    def _console_float(self, value):
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            raise UserError(_("'%s' is not a valid number.", value))

    def _console_shipment(self, shipment_id):
        shipment = self.browse(int(shipment_id)).exists()
        if not shipment or not shipment.is_freight:
            raise UserError(_("This shipment no longer exists."))
        return shipment

    def action_freight_print_summary(self):
        """PDF: the shipment summary (parties, dates, carrier, cargo, instructions)."""
        return self.env.ref('freight_management_system.action_report_freight_shipment').report_action(self)

    def action_freight_print_options(self):
        """PDF for the customer: the priced options to choose from (customer price and transit time only)."""
        self.ensure_one()
        self._freight_sync_handling_surcharges()
        if not self._freight_option_cards():
            raise UserError(_("Enter a margin on at least one carrier quote before printing the options."))
        return self.env.ref('freight_management_system.action_report_freight_options').report_action(self)

    def action_freight_send_options(self):
        """E-mail the priced options (the PDF attached) to the customer, before any carrier is booked."""
        self.ensure_one()
        self._freight_sync_handling_surcharges()
        if not self._freight_option_cards():
            raise UserError(_("Enter a margin on at least one carrier quote before sending the options."))
        if not self.owner_id:
            raise UserError(_("Select the customer first."))
        template = self.env.ref('freight_management_system.mail_template_freight_options')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Send the options to %s", self.owner_id.name),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_model': 'stock.picking',
                'default_res_ids': self.ids,
                'default_template_id': template.id,
                'default_composition_mode': 'comment',
                'force_email': True,
            },
        }

    def action_freight_send_docs_request(self):
        """E-mail the customer a separate message with the page where they upload the documents we need."""
        self.ensure_one()
        if not self.owner_id:
            raise UserError(_("Select the customer first."))
        if not self._freight_docs_for_customer():
            raise UserError(_("No documents are required from the customer for this shipment."))
        template = self.env.ref('freight_management_system.mail_template_freight_docs_request')
        return {
            'type': 'ir.actions.act_window',
            'name': _("Ask %s for the documents", self.owner_id.name),
            'res_model': 'mail.compose.message',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_model': 'stock.picking',
                'default_res_ids': self.ids,
                'default_template_id': template.id,
                'default_composition_mode': 'comment',
                'force_email': True,
            },
        }

    @api.model
    def freight_console_docs_link(self, shipment_id):
        """The page link where the customer uploads the documents, to paste in a message."""
        shipment = self._console_shipment(shipment_id)
        if not shipment._freight_docs_for_customer():
            raise UserError(_("No documents are required from the customer for this shipment."))
        return shipment._freight_docs_link()

    def _freight_customer_options(self):
        """The whole-shipment quotes that have a customer price, cheapest first: what the customer can choose."""
        self.ensure_one()
        quotes = self.freight_quote_ids.filtered(
            lambda q: q.state != 'cancel' and not q.freight_leg_id and q.freight_customer_price > 0)
        return quotes.sorted(lambda q: (q.freight_customer_price, q.freight_lead_time or 999))

    def action_freight_open_console(self):
        """Open the console on this shipment."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('freight_management_system.action_freight_console')
        action['context'] = {'active_shipment_id': self.id}
        return action

    # ------------------------------------------------------------------
    # bootstrap / lists
    # ------------------------------------------------------------------
    @api.model
    def _console_package_types(self):
        """Packing types, the ones with a 'when to use' hint first; one entry per name
        (other apps may add their own 'Pallet' or 'Box')."""
        types = self.env['stock.package.type'].sudo().search([])  # reference data, any freight user reads it
        types = types.sorted(lambda t: (not t.freight_use_for, t.sequence, t.id))
        seen, result = set(), []
        for t in types:
            key = t.name.strip().lower()
            if key not in seen:
                seen.add(key)
                result.append({'id': t.id, 'name': t.name, 'hint': t.freight_use_for or ''})
        return result

    @api.model
    def freight_console_bootstrap(self):
        """Everything the console loads once: lists, currencies, charges, modes and the user's rights."""
        Product = self.env['product.product']
        # every commodity has a product; its id keys the cargo lines
        commodities = self.env['freight.commodity'].search([('product_id', '!=', False)])
        # each class starts with its catch-all commodity (General Cargo, Dangerous Goods...)
        catch_all = self.env.ref('freight_management_system.product_cargo_general', raise_if_not_found=False)
        commodities = commodities.sorted(lambda c: (c.category_id.sequence, c.category_id.name or '',
                                                     c.product_id != catch_all, c.name))
        charges = Product.search([('categ_id', 'child_of', self.env.ref('freight_management_system.product_category_charges').id)])
        return {
            'modes': [{'value': v, 'label': line} for v, line in FREIGHT_MODES],
            'leg_modes': [{'value': v, 'label': line} for v, line in LEG_MODES],
            'stages': [{'value': v, 'label': line} for v, line in FREIGHT_STAGES],
            'commodities': [{'id': c.product_id.id, 'commodity_id': c.id, 'name': c.name, 'weight': c.weight,
                             'volume': c.volume, 'category': c.category_id.name, 'hint': c.use_for or ''} for c in commodities],
            'charges': [{'id': p.id, 'name': p.display_name} for p in charges],
            'surcharge_products': [{'id': p.id, 'name': p.display_name} for p in charges
                                   if p != self.env.ref('freight_management_system.product_charge_line_haul')],
            'package_types': self._console_package_types(),
            'carriers': self._console_carriers(),
            'countries': [{'id': c.id, 'name': c.name} for c in self.env['res.country'].search([], order='name')],
            'transport_modes': [{'id': m.id, 'name': m.name} for m in self.env['freight.transport.mode'].search([])],
            'is_dg_manager': can_maintain_carrier_dg(self.env),  # may tick a carrier's dangerous goods approval
            'is_stock_manager': self.env.user.has_group(GROUP_STOCK_MANAGER),
            'is_head': self.env.user.has_group(GROUP_HEAD),
            'is_finance': is_finance(self.env),
            'can_verify_docs': can_verify_any_document(self.env),
            'brokers': [{'id': b.id, 'name': b.name, 'currency_id': b.property_purchase_currency_id.id or False} for b in
                        self.env['res.partner'].search([('freight_is_broker', '=', True)], order='name')],
            'clearance_port_types': CLEARANCE_PORT_TYPES,
            'company_country_id': self.env.company.country_id.id or False,
            'currency_id': self.env.company.currency_id.id,
            'currencies': [{'id': c.id, 'name': c.name, 'symbol': c.symbol, 'rate': c.rate}
                           for c in self.env['res.currency'].search([('active', '=', True)])],
            'user_name': self.env.user.name,
        }

    @api.model
    def _console_carriers(self):
        carriers = self.env['res.partner'].search([('is_freight_carrier', '=', True)], order='name')
        return [{'id': c.id, 'name': c.name, 'rating': c.freight_rating,
                 } for c in carriers]

    @api.model
    def console_search_ports(self, point=None, query='', country_id=None, limit=30):
        """Search active freight.port records for the console clearance place typeahead."""
        self.check_access('read')
        Port = self.env['freight.port']
        domain = [('active', '=', True)]
        allowed = CLEARANCE_PORT_TYPES.get(point)
        if allowed:
            domain.append(('port_type', 'in', allowed))
        q = (query or '').strip()
        if q:
            domain += ['|', '|', ('name', 'ilike', q), ('code', 'ilike', q), ('iata_code', 'ilike', q)]
        limit = min(max(int(limit or 30), 1), 50)
        cid = int(country_id) if country_id else False
        if cid:
            preferred = Port.search(domain + [('country_id', '=', cid)], order='name', limit=limit)
            remaining = limit - len(preferred)
            if remaining > 0:
                others = Port.search(domain + [('country_id', '!=', cid)], order='name', limit=remaining)
                ports = preferred | others
            else:
                ports = preferred
        else:
            ports = Port.search(domain, order='name', limit=limit)
        return [{'id': p.id, 'name': p.display_name, 'port_type': p.port_type} for p in ports]

    @api.model
    def freight_console_list(self, search='', list_filter='all', limit=80):
        """The shipments of the console list, filtered and searched."""
        base = [('is_freight', '=', True), ('state', '!=', 'cancel')]
        domain = base + LIST_FILTERS.get(list_filter, [])
        if search:
            domain += ['|', '|', '|', ('name', 'ilike', search), ('freight_route', 'ilike', search),
                       ('owner_id', 'ilike', search), ('freight_carrier_id', 'ilike', search)]
        shipments = self.search(domain, limit=limit, order='write_date desc, id desc')
        counts = {key: self.search_count(base + dom) for key, dom in LIST_FILTERS.items()}
        return {
            'counts': counts,
            'shipments': [s._console_row() for s in shipments],
        }

    def _console_row(self):
        """Compact shipment payload used by the list and the operations board."""
        self.ensure_one()
        s = self
        stages = dict(FREIGHT_STAGES)
        modes = dict(FREIGHT_MODES)
        return {
            'id': s.id, 'name': s.name, 'route': s.freight_route or _("Route not set"),
            'origin': s.pickup_partner_id.city or s.pickup_partner_id.name or '',
            'destination': s.partner_id.city or s.partner_id.name or '',
            'customer': s.owner_id.commercial_partner_id.name or '',
            'mode': modes.get(s.freight_mode, ''), 'mode_key': s.freight_mode or '',
            'stage': s.freight_stage, 'stage_label': stages[s.freight_stage],
            'late': s.freight_is_late, 'late_label': s.freight_late_label or '',
            'docs_overdue': s.freight_docs_overdue, 'cancel_requested': s.freight_cancel_requested,
            'pickup_date': self._console_dt(s.scheduled_date),
            'eta': self._console_dt(s.freight_eta), 'carrier': s.freight_carrier_names or s.freight_carrier_id.name or '',
            'quote_count': s.freight_quote_count, 'quote_min': secret(self.env, s, 'freight_quote_min'),
            'price': s.freight_price,
            'leg_count': s.freight_leg_count,
            'leg_label': s._console_leg_label(),
        }

    def _console_leg_label(self):
        """'Leg 2 of 3 · Ocean' for an intermodal shipment (empty otherwise)."""
        self.ensure_one()
        leg = self.freight_current_leg_id
        if not leg:
            return ''
        modes = dict(LEG_MODES)
        return _("%(leg)s of %(total)s · %(mode)s", leg=leg.name, total=self.freight_leg_count,
                 mode=modes.get(leg.mode, ''))

    @api.model
    def _console_day_bounds(self, days=0):
        """UTC (naive) bounds of the user's local day, shifted by ``days``."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        today = datetime.now(tz).date() + timedelta(days=days)
        start = tz.localize(datetime.combine(today, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    # flag key -> (sort priority, tone, action label, step, server method)
    _CONSOLE_FLAGS = {
        'late': (0, 'down', _lt("Update ETA"), 'dispatch', False),
        'pod': (1, 'warn', _lt("Upload POD"), 'documents', False),
        'quote': (2, 'warn', _lt("Request quotes"), 'quotes', 'freight_console_request_quotes'),
        'book': (3, 'accent', _lt("Book"), 'quotes', False),
        'pickup': (4, 'accent', _lt("Dispatch"), 'dispatch', False),
        'invoice': (5, 'money', _lt("Invoice"), 'billing', False),
        'waiting': (6, 'muted', False, 'quotes', False),
    }

    def _console_flag(self, today_end):
        """The single problem or pending action of a load, flagged on its row."""
        self.ensure_one()
        s = self
        if s.freight_is_late:
            key, label = 'late', s.freight_late_label or _("Late")
        elif s.freight_stage in ('draft', 'quoting'):
            if not s.freight_quote_ids:
                key, label = 'quote', _("No quotes")
            elif s.sudo().freight_quote_min > 0:
                key, label = 'book', _("%s quoted", len(s.freight_quote_ids.filtered(lambda q: q.amount_untaxed > 0)))
            else:
                key, label = 'waiting', _("Awaiting prices")
        elif s.freight_stage in ('booked', 'confirmed') and s.scheduled_date and s.scheduled_date < today_end:
            key, label = 'pickup', _("Pickup due")
        elif s.freight_stage == 'delivered' and s.freight_pod_status != 'done':
            key, label = 'pod', _("No POD")
        elif s.freight_stage == 'delivered' and s.freight_billing_status in ('to_quote', 'to_invoice'):
            key, label = 'invoice', _("To invoice")
        else:
            return False
        priority, tone, action, step, method = self._CONSOLE_FLAGS[key]
        return {'key': key, 'label': label, 'tone': tone, 'priority': priority,
                'action': str(action) if action else False, 'step': step, 'method': method}

    def _console_scopes(self, today_end):
        """The work queues a load sits in: the one place the home rules live, so a queue's count and its
        list (both built from these scopes) cannot disagree."""
        self.ensure_one()
        stage = self.freight_stage
        booked = self.freight_fully_selected  # a carrier rate is selected for the customer (or booked)
        # the customer order of someone else's shipment is only read here, as a status
        order = self.freight_sale_id.sudo()
        scopes = []
        if stage != 'delivered':
            scopes.append('open')
        if self.freight_is_late:
            scopes.append('late')
        if stage in ('draft', 'quoting') and not booked:
            priced = self.freight_quote_ids.filtered(lambda q: q.state in ('draft', 'sent') and q.amount_untaxed > 0)
            scopes.append('book' if priced else 'prices')
        if booked and (not order or order.state == 'draft'):
            scopes.append('customer_quote')
        elif order.state == 'sent':
            scopes.append('customer_ok')
        if stage in ('booked', 'confirmed') and self.scheduled_date and self.scheduled_date < today_end:
            scopes.append('pickup')
        if stage == 'delivered' and self.freight_pod_status != 'done':
            scopes.append('pod')
        if self.freight_docs_to_verify:
            scopes.append('verify')
        if self.freight_invoice_ready and self.freight_billing_status == 'to_invoice':
            scopes.append('invoice')
        return scopes

    @api.model
    def freight_console_home(self):
        """Home: the loads that need someone, sorted into work queues.

        Each row carries the queues it belongs to (``scopes``); a load can sit in
        several (late and waiting for the customer's OK, for instance)."""
        base = [('is_freight', '=', True), ('state', '!=', 'cancel')]
        _today_start, today_end = self._console_day_bounds()
        open_loads = self.search(base + [('freight_stage', '!=', 'delivered')])
        # delivered loads still owed something: POD, customer quote/OK or invoice
        # (POD and billing status are computed, not stored: filter in Python)
        delivered = self.search(base + [('freight_stage', '=', 'delivered')], order='date_done desc', limit=300)
        delivered = delivered.filtered(lambda s: s.freight_pod_status != 'done'
                                       or s.freight_billing_status in ('to_quote', 'to_invoice')
                                       or s.freight_docs_to_verify
                                       or s.freight_sale_id.sudo().state in ('draft', 'sent'))
        rows = []
        for load in open_loads | delivered:
            stage = load.freight_stage
            scopes = load._console_scopes(today_end)
            if not scopes:
                continue
            row = load._console_row()
            if stage == 'delivered':
                when = ('done', load.date_done)
            elif stage in MOVING_STAGES:
                when = ('eta', load.freight_eta)
            else:
                when = ('pickup', load.scheduled_date)
            row.update({
                'flag': load._console_flag(today_end),
                'scopes': scopes,
                'when_kind': when[0],
                'when': self._console_dt(when[1]),
                'carrier': load.freight_carrier_names or load.freight_carrier_id.name or '',
                'docs_waiting': load.freight_docs_to_verify_text or '',
            })
            rows.append(row)
        rows.sort(key=lambda r: (r['flag']['priority'] if r['flag'] else 9, r['when'] or '9999'))
        user = self.env.user
        counts = {}
        for row in rows:
            for scope in row['scopes']:
                counts[scope] = counts.get(scope, 0) + 1
        partner_count = self.env['res.partner'].search_count(self._console_partner_domain())
        counts['partners'] = partner_count
        return {
            'rows': rows,
            'counts': counts,
            'user': user.name.split(' ')[0] if user.name else '',
            'has_data': bool(self.search_count(base, limit=1)),
            'upcoming': self._console_upcoming(base),
            'partner_count': partner_count,
        }

    @api.model
    def _console_upcoming(self, base, days=7, limit=10):
        """Pickups and deliveries (ETA) from now to ``days`` ahead, soonest first."""
        now = fields.Datetime.now()
        _start, end = self._console_day_bounds(days)
        loads = self.search(base + [('freight_stage', '!=', 'delivered'), '|',
                                    '&', ('scheduled_date', '>=', now), ('scheduled_date', '<', end),
                                    '&', ('freight_eta', '>=', now), ('freight_eta', '<', end)])
        events = []
        for load in loads:
            base_row = {'id': load.id, 'name': load.name,
                        'origin': load.pickup_partner_id.city or load.pickup_partner_id.name or '',
                        'destination': load.partner_id.city or load.partner_id.name or '',
                        'customer': load.owner_id.commercial_partner_id.name or ''}
            if load.freight_stage in ('draft', 'quoting', 'booked', 'confirmed') and load.scheduled_date \
                    and now <= load.scheduled_date < end:
                events.append(dict(base_row, kind='pickup', when=self._console_dt(load.scheduled_date)))
            if load.freight_stage in ACTIVE_STAGES and load.freight_eta and now <= load.freight_eta < end:
                events.append(dict(base_row, kind='delivery', when=self._console_dt(load.freight_eta)))
        events.sort(key=lambda e: e['when'])
        return events[:limit]

    @api.model
    def freight_console_leads(self, search=''):
        """The open freight leads that can be turned into a shipment (none for a user without CRM rights)."""
        if not self.env['crm.lead'].has_access('read'):
            return []
        domain = [('type', '=', 'opportunity'), ('active', '=', True), ('won_status', '!=', 'lost'),
                  ('freight_shipment_ids', '=', False), ('freight_mode', '!=', False)]
        if search:
            domain += ['|', '|', ('name', 'ilike', search), ('partner_name', 'ilike', search),
                       ('partner_id', 'ilike', search)]
        leads = self.env['crm.lead'].search(domain, limit=60, order='create_date desc')
        modes = dict(FREIGHT_MODES)
        return [{
            'id': lead.id, 'name': lead.name,
            'customer': lead.partner_id.display_name or lead.partner_name or lead.contact_name or '',
            'email': lead.email_from or '', 'phone': lead.phone or '',
            'origin': lead.freight_origin or '', 'destination': lead.freight_destination or '',
            'mode': modes.get(lead.freight_mode, ''),
            'direction': lead.freight_direction or '',
            'cargo': html_to_inner_content(lead.freight_cargo),
            'stage': lead.stage_id.name or '', 'revenue': lead.expected_revenue,
        } for lead in leads]

    # ------------------------------------------------------------------
    # leads (crm.lead)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_create_lead(self, vals):
        """Create a lead from a price request typed in the console."""
        partner = self.env['res.partner'].browse(int(vals.get('partner_id') or 0)).exists()
        if not partner:
            raise UserError(_("Choose the contact who asked for the price."))
        origin = (vals.get('origin_place') or {}).get('city') or vals.get('origin') or '?'
        dest = (vals.get('destination_place') or {}).get('city') or vals.get('destination') or '?'
        lead = self.env['crm.lead'].create({
            'name': _("%(name)s · %(origin)s → %(dest)s", name=partner.commercial_partner_id.name or partner.name,
                      origin=origin, dest=dest),
            'type': 'opportunity',
            'partner_id': partner.id,
            'email_from': vals.get('email') or partner.email or False,
            'phone': vals.get('phone') or partner.phone or False,
            'freight_mode': vals.get('mode') or False,
            'freight_direction': vals.get('direction') if vals.get('direction') in ('export', 'import') else False,
            'freight_origin': vals.get('origin') or False,
            'freight_destination': vals.get('destination') or False,
            'freight_origin_place': vals.get('origin_place') or False,
            'freight_destination_place': vals.get('destination_place') or False,
            'freight_cargo': False if is_html_empty(vals.get('cargo')) else vals['cargo'],
            'user_id': self.env.uid,
        })
        return lead.id

    # ------------------------------------------------------------------
    # inquiry context: route, lane history and customer, shown beside the form
    # ------------------------------------------------------------------
    @staticmethod
    def _console_city(text, place):
        if place and place.get('city'):
            return place['city']
        return (text or '').split(',')[0].strip()

    @staticmethod
    def _console_distance_km(a, b):
        if not (a and b) or None in (a.get('lat'), a.get('lon'), b.get('lat'), b.get('lon')):
            return None
        lat1, lon1, lat2, lon2 = map(math.radians, (a['lat'], a['lon'], b['lat'], b['lon']))
        h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
        return round(2 * 6371 * math.asin(math.sqrt(h)))

    @api.model
    def freight_console_inquiry_context(self, vals):
        """Everything worth knowing while logging an inquiry; never raises on partial input."""
        vals = vals or {}
        origin = self._console_city(vals.get('origin'), vals.get('origin_place'))
        dest = self._console_city(vals.get('destination'), vals.get('destination_place'))
        mode = vals.get('mode') or False
        modes = dict(FREIGHT_MODES)
        result = {
            'origin': origin, 'destination': dest,
            'distance_km': self._console_distance_km(vals.get('origin_place'), vals.get('destination_place')),
            'lane': None, 'customer': None,
            'currency_id': self.env.company.currency_id.id,
        }
        base = [('is_freight', '=', True), ('state', '!=', 'cancel')]
        if origin and dest:
            loads = self.search(base + [('pickup_partner_id.city', '=ilike', origin), ('partner_id.city', '=ilike', dest)],
                                order='create_date desc', limit=200)
            priced = loads.filtered(lambda p: p.freight_price > 0)
            delivered = loads.filtered(lambda p: p.freight_stage == 'delivered' and p.date_done)
            transit = [(p.date_done - p.scheduled_date).total_seconds() / 86400
                       for p in delivered if p.scheduled_date and p.date_done > p.scheduled_date]
            by_mode = {}
            for load in priced:
                row = by_mode.setdefault(load.freight_mode, {'mode': load.freight_mode, 'label': modes.get(load.freight_mode, ''),
                                                              'loads': 0, 'price': 0.0, 'margin': 0.0})
                row['loads'] += 1
                row['price'] += load.freight_price
                row['margin'] += secret(self.env, load, 'freight_margin')
            for row in by_mode.values():
                row['avg_price'] = row['price'] / row['loads']
                row['margin_pct'] = round(row['margin'] / row['price'] * 100, 1) if row['price'] else None
            carriers = {}
            for load in loads.filtered('freight_carrier_id'):
                c = carriers.setdefault(load.freight_carrier_id.id, {'name': load.freight_carrier_id.name, 'loads': 0,
                                                                     'cost': 0.0, 'timed': 0, 'on_time': 0})
                c['loads'] += 1
                c['cost'] += secret(self.env, load, 'freight_cost')
                if load in delivered and load.freight_eta:
                    c['timed'] += 1
                    c['on_time'] += int(load.date_done <= load.freight_eta)
            for c in carriers.values():
                c['avg_cost'] = c['cost'] / c['loads'] if c['cost'] else None
                c['on_time_pct'] = round(c['on_time'] / c['timed'] * 100) if c['timed'] else None
            selected = by_mode.get(mode)
            revenue = sum(priced.mapped('freight_price'))
            result['lane'] = {
                'loads': len(loads),
                'delivered': len(delivered),
                'avg_price': (selected or {}).get('avg_price') or (revenue / len(priced) if priced else None),
                'price_basis': (selected and selected['label']) or (priced and _("all modes")) or '',
                'price_base': (selected or {}).get('loads') or len(priced),
                'margin_pct': round(secret_sum(self.env, priced, 'freight_margin') / revenue * 100, 1) if revenue else None,
                'transit_days': round(sum(transit) / len(transit), 1) if transit else None,
                'modes': sorted(by_mode.values(), key=lambda r: -r['loads']),
                'carriers': sorted(carriers.values(), key=lambda c: -c['loads'])[:4],
                'recent': [{
                    'id': p.id, 'name': p.name, 'mode_key': p.freight_mode or '',
                    'date': self._console_dt(p.date_done or p.scheduled_date or p.create_date),
                    'price': p.freight_price, 'carrier': p.freight_carrier_id.name or '',
                    'stage_label': dict(FREIGHT_STAGES).get(p.freight_stage, ''),
                } for p in loads[:4]],
            }
        contact = self.env['res.partner'].browse(int(vals.get('partner_id') or 0)).exists()
        if contact:
            partner = contact.commercial_partner_id
            shipments = self.search(base + [('owner_id', 'child_of', partner.id)], order='create_date desc')
            delivered = shipments.filtered(lambda p: p.freight_stage == 'delivered')
            last = shipments[:1]
            result['customer'] = {
                'id': partner.id,
                'name': partner.name,
                'contact': contact.name if contact != partner else '',
                'city': partner.city or '',
                'country': partner.country_id.code or '',
                'shipments': len(shipments),
                'open': len(shipments) - len(delivered),
                'revenue': sum(delivered.mapped('freight_price')),
                'last': last and {'name': last.name, 'route': last.freight_route or '',
                                  'date': self._console_dt(last.create_date)},
                'inquiries': self.env['crm.lead'].search_count([
                    ('partner_id', 'child_of', partner.id), ('type', '=', 'opportunity'),
                    ('freight_shipment_ids', '=', False), ('active', '=', True)])
                if self.env['crm.lead'].has_access('read') else 0,
            }
        return result

    @api.model
    def freight_console_convert_lead(self, lead_id):
        """Turn a lead into a shipment and return its id."""
        lead = self.env['crm.lead'].browse(int(lead_id)).exists()
        if not lead:
            raise UserError(_("This lead no longer exists."))
        action = lead.action_freight_convert_to_shipment()
        return action['res_id']

    # ------------------------------------------------------------------
    # partners (res.partner)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_search_partners(self, term, kind='any', limit=8, scope=None):
        """Search customers, carriers or contacts for the console pickers.

        ``scope`` (``{shipment_id, leg_id, through}``) keeps only the carriers that cover that route.
        """
        domain = [('name', 'ilike', term)] if term else []
        if kind == 'carrier':
            domain.append(('is_freight_carrier', '=', True))
        elif kind == 'contact':
            # inquiry contact: a person or a company, found by name, company, email or phone
            domain = ['|', '|', '|', ('complete_name', 'ilike', term), ('email', 'ilike', term),
                      ('phone', 'ilike', term), ('commercial_company_name', 'ilike', term)] if term else []
            domain.append(('is_freight_carrier', '=', False))
        if kind == 'carrier' and scope and scope.get('shipment_id'):
            shipment = self._console_shipment(scope['shipment_id'])
            leg = self._console_leg(shipment, scope['leg_id']) if scope.get('leg_id') else self.env['freight.leg']
            through = bool(scope.get('through')) or None
            partners = self.env['res.partner']
            for carrier in self.env['res.partner'].search(domain, order='is_company desc, name'):
                try:
                    shipment._freight_check_coverage(carrier, leg, through=through)
                except UserError:
                    continue
                partners |= carrier
                if len(partners) >= limit:
                    break
        else:
            partners = self.env['res.partner'].search(domain, limit=limit, order='is_company desc, name')
        return [self._console_partner(p) for p in partners]

    @api.model
    def freight_console_create_partner(self, text, kind='any'):
        """'Name, City' creates a partner with a city (used for the route)."""
        name, _sep, city = (text or '').partition(',')
        name, city = name.strip(), city.strip()
        if not name:
            raise UserError(_("A name is required."))
        vals = {'name': name, 'city': city or False}
        if kind == 'carrier':
            vals.update(is_freight_carrier=True, is_company=True, supplier_rank=1)
        elif kind == 'customer':
            vals.update(is_company=True, customer_rank=1)
        return self._console_partner(self.env['res.partner'].create(vals))

    @api.model
    def _console_partner_domain(self):
        """The partners listed in the console: active ones, but not the users' own or the companies' partners."""
        companies = self.env['res.company'].sudo().search([]).partner_id.ids
        return [('active', '=', True), ('user_ids', '=', False), ('id', 'not in', companies)]

    @api.model
    def freight_console_partners(self, limit=500):
        """The partners panel: customers, carriers, customs brokers and other contacts, by name."""
        Partner = self.env['res.partner']
        partners = Partner.search(self._console_partner_domain(), order='name, id', limit=int(limit))
        labels = {'carrier': _("Carrier"), 'broker': _("Customs broker"), 'customer': _("Customer"), 'contact': _("Contact")}
        rows = []
        for partner in partners:
            kind = ('carrier' if partner.is_freight_carrier else 'broker' if partner.freight_is_broker
                    else 'customer' if partner.customer_rank else 'contact')
            rows.append({
                'id': partner.id, 'name': partner.display_name or '', 'kind': kind, 'kind_label': labels[kind],
                'phone': partner.phone or '', 'email': partner.email or '',
                'city': partner.city or '',
            })
        return rows

    @api.model
    def freight_console_save_partner(self, kind, vals):
        """The console's 'New customer / carrier / customs broker' panel."""
        name = (vals.get('name') or '').strip()
        if not name:
            raise UserError(_("A name is required."))
        if kind not in ('customer', 'carrier', 'broker'):
            raise UserError(_("Unknown contact type."))
        data = {'name': name, 'is_company': True}
        for key in ('email', 'phone', 'street', 'city', 'zip', 'vat'):
            if (vals.get(key) or '').strip():
                data[key] = vals[key].strip()
        if vals.get('country_id'):
            data['country_id'] = int(vals['country_id'])
        currency = int(vals['currency_id']) if vals.get('currency_id') else (
            self.env['res.country'].browse(int(vals['country_id'])).currency_id.id if vals.get('country_id') else False)
        if currency and kind in ('carrier', 'broker'):
            data['property_purchase_currency_id'] = currency  # what they quote and bill in
        if kind == 'customer':
            data['customer_rank'] = 1
        elif kind == 'carrier':
            data.update(is_freight_carrier=True, supplier_rank=1,
                        freight_preferred=bool(vals.get('preferred')),
                        freight_rating=min(max(self._console_float(vals.get('rating')), 0.0), 5.0),
                        freight_mode_ids=[fields.Command.set([int(i) for i in vals.get('mode_ids') or []])],
                        freight_country_ids=[fields.Command.set([int(i) for i in vals.get('country_ids') or []])])
            if vals.get('dg_approved'):
                data.update(dg_approved=True, dg_license_number=(vals.get('dg_license_number') or '').strip() or False,
                            dg_license_expiry=vals.get('dg_license_expiry') or False,
                            dg_license_file=vals.get('dg_license_file') or False,
                            dg_license_filename=vals.get('dg_license_filename') or False)
        else:
            data.update(freight_is_broker=True, supplier_rank=1)
        partner = self.env['res.partner'].create(data)
        return self._console_partner(partner)

    @api.model
    def freight_console_payment_options(self, move_id):
        """What the payment panel needs: the document, the open amount and the journals to pay from."""
        move = self.env['account.move'].browse(int(move_id)).exists()
        if not move or move.state != 'posted':
            raise UserError(_("Post the document before registering a payment."))
        journals = self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash')), ('company_id', '=', move.company_id.id)])
        return {
            'move_id': move.id, 'name': move.name, 'partner': move.partner_id.name or '',
            'inbound': move.is_inbound(), 'amount': move.amount_total, 'residual': move.amount_residual,
            'currency': move.currency_id.symbol or move.currency_id.name,
            'currency_id': move.currency_id.id, 'date': fields.Date.to_string(fields.Date.context_today(self)),
            'memo': move.name or '',
            'journals': [{'id': j.id, 'name': j.name, 'type': j.type} for j in journals],
            'shipment_id': move.freight_shipment_id.id or False,
        }

    @api.model
    def freight_console_register_payment(self, move_id, journal_id, amount, date, memo=''):
        """Register a payment on an invoice or a bill from the billing step."""
        move = self.env['account.move'].browse(int(move_id)).exists()
        if not move or move.state != 'posted':
            raise UserError(_("Post the document before registering a payment."))
        amount = self._console_float(amount)
        if amount <= 0:
            raise UserError(_("Enter the amount paid."))
        if not journal_id:
            raise UserError(_("Choose the bank or cash journal."))
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({
                'journal_id': int(journal_id), 'amount': amount,
                'payment_date': date or fields.Date.context_today(self), 'communication': memo or move.name,
            })
        wizard._create_payments()
        return move.freight_shipment_id.id or True

    # ------------------------------------------------------------------
    # shipment read
    # ------------------------------------------------------------------
    def _console_can_replan(self):
        self.ensure_one()
        return bool(self.state not in ('done', 'cancel') and self.freight_stage in (
            'draft', 'quoting', 'booked', 'confirmed', 'picked_up'))

    @api.model
    def _console_order_lines(self, order):
        """The customer's order as the Billing step lists it: no sections or notes, no empty zero lines, and a
        label that is always text (the product's name when the line has no name)."""
        lines = []
        for line in order.order_line:
            name = (line.name or '').strip()
            product = line.product_id.display_name or ''
            if line.display_type or (not name and not product and not line.price_subtotal):
                continue
            lines.append({'id': line.id, 'product': product or name, 'name': name or product,
                          'qty': line.product_uom_qty, 'price': line.price_unit, 'subtotal': line.price_subtotal})
        return lines

    @api.model
    def freight_console_read(self, shipment_id):
        """Everything the console shows for one shipment, in one dictionary."""
        s = self._console_shipment(shipment_id)
        is_stock_manager = has_group(self.env, GROUP_STOCK_MANAGER)
        stages = dict(FREIGHT_STAGES)
        reached = STAGE_ORDER.index(s.freight_stage)
        moves = s.move_ids.filtered(lambda m: m.state != 'cancel')
        quotes = s.freight_quote_ids.sorted(lambda q: (q.state == 'cancel', q.freight_amount_company or 0))
        moves_acc = s.freight_invoice_ids.filtered(lambda m: m.state != 'cancel')
        invoices = moves_acc.filtered(lambda m: m.move_type in ('out_invoice', 'out_refund'))
        bills = (moves_acc - invoices).filtered(lambda m: not m.freight_customs_bill)
        customs_bills = (moves_acc - invoices).filtered('freight_customs_bill')
        order = s.freight_sale_id.sudo()  # read-only summary; changing the order keeps the user's own rights
        steps_done = {
            'details': bool(s.owner_id and s.pickup_partner_id and s.partner_id),
            'cargo': bool(moves),
            'legs': bool(s.freight_leg_ids) and all(line.origin_id and line.dest_id for line in s.freight_leg_ids),
            'quotes': s.freight_fully_booked and order.state == 'sale',
            'dispatch': s.freight_stage == 'delivered',
            'documents': s.freight_bol_status in ('done',) and s.freight_awb_status in ('done', 'na')
                         and s.freight_pod_status == 'done'
                         and s.freight_customs_status in ('done', 'na'),
            'billing': s.freight_billing_status == 'paid' and all(b.payment_state in ('paid', 'in_payment') for b in bills.filtered(lambda b: b.state == 'posted')) and bool(bills),
        }
        return {
            'id': s.id,
            'name': s.name,
            'state': s.state,
            'stage': s.freight_stage,
            'stage_label': stages[s.freight_stage],
            'stage_index': reached,
            'mode': s.freight_mode,
            'route': s.freight_route or '', 'same_place_warning': s.freight_same_place_warning or '',
            'cargo_type': s.freight_cargo_type or False,
            'cargo_type_label': dict(SHIPMENT_CARGO_TYPES).get(s.freight_cargo_type, ''),
            'dg_summary': s.freight_dg_summary or '',
            'late': s.freight_is_late,
            'late_label': s.freight_late_label or '',
            'docs_overdue': s.freight_docs_overdue, 'can_replan': s._console_can_replan(),
            'cancel_requested': s.freight_cancel_requested, 'cancel_reason': s.freight_cancel_request_reason or '',
            'dates_confirm': s.freight_dates_confirm,
            'customer': self._console_partner(s.owner_id),
            'direction': s.freight_direction or '',
            'pickup': self._console_partner(s.pickup_partner_id),
            'delivery': self._console_partner(s.partner_id),
            'pickup_contact': s.freight_pickup_contact or '', 'pickup_phone': s.freight_pickup_phone or '',
            'delivery_contact': s.freight_delivery_contact or '', 'delivery_phone': s.freight_delivery_phone or '',
            'carrier': self._console_partner(s.freight_carrier_id),
            'pickup_date': self._console_dt(s.scheduled_date),
            'eta': self._console_dt(s.freight_eta),
            'customer_budget': s.freight_customer_budget or 0.0,
            'budget_currency_id': (s.freight_budget_currency_id or s.currency_id).id,
            'delivered_on': self._console_dt(s.date_done),
            'tracking_ref': s.freight_tracking_ref or '',
            'instructions': '' if is_html_empty(s.note) else s.note,
            'lead': {'id': s.freight_lead_id.id, 'name': s.sudo().freight_lead_id.name} if s.freight_lead_id else False,  # the Stock Team has no CRM access
            'milestones': {
                'booked': self._console_dt(s.freight_date_booked),
                'confirmed': self._console_dt(s.freight_date_confirmed),
                'picked_up': self._console_dt(s.freight_date_picked_up),
                'in_transit': self._console_dt(s.freight_date_in_transit),
                'out_for_delivery': self._console_dt(s.freight_date_out_for_delivery),
                'delivered': self._console_dt(s.date_done),
            },
            'has_sale': bool(s.freight_sale_id),
            'cargo_lock': s._console_cargo_lock(),
            'route_lock': s._console_route_lock(),
            'cargo': [{
                'id': m.id, 'product_id': m.product_id.id, 'product': m.product_id.display_name,
                'description': m.description_picking if m.description_picking != m.product_id.display_name else '',
                'qty': m.product_uom_qty, 'uom': m.uom_id.name,
                'package_type_id': m.freight_package_type_id.id or False,
                'package_type': m.freight_package_type_id.sudo().name or '',
                'weight': m.freight_weight, 'volume': m.freight_volume, 'measured': m.freight_measured, 'state': m.state,
                'cargo_type': m.freight_cargo_type or 'normal',
            } for m in moves],
            'totals': {'packages': s.freight_total_packages, 'weight': s.freight_total_weight,
                       'volume': s.freight_total_volume},
            'quotes': [s._console_quote(q) for q in quotes],
            'legs': s._console_legs(),
            'fully_booked': s.freight_fully_booked,
            'fully_selected': s.freight_fully_selected,
            'accepted': s._freight_accepted(),
            'can_book_now': s._freight_accepted() or s.sudo().freight_book_override,
            'carriers_involved': s.freight_carrier_names or '',
            'leg_summary': s.freight_leg_summary or '',
            'options': s._console_options(),
            'pickup_mode': s.freight_pickup_mode, 'delivery_mode': s.freight_delivery_mode,
            'surcharges': [{'id': sc.id, 'name': sc.name, 'amount': sc.amount, 'source': sc.source,
                            'currency_id': sc.currency_id.id, 'basis': sc.basis or ''}
                           for sc in s.freight_surcharge_ids],
            'surcharge_total': s.freight_surcharge_total,
            'payment_option': s.freight_payment_option, 'advance_percent': s.freight_advance_percent,
            'quote_min': secret(self.env, s, 'freight_quote_min'),
            'quote_max': secret(self.env, s, 'freight_quote_max'),
            'documents': {
                key: {
                    'filename': s[fname] or '',
                    'has_file': bool(s[ffile]),
                    'status': s[fstatus],
                    'can_upload': (
                        STAGE_ORDER.index(s.freight_stage) >= STAGE_ORDER.index('out_for_delivery')
                        if key == 'pod'
                        else (
                            s.freight_export_customs_required
                            and STAGE_ORDER.index(s.freight_stage) >= STAGE_ORDER.index('confirmed')
                        ) if key == 'customs'
                        else (
                            s.freight_import_customs_required
                            and STAGE_ORDER.index(s.freight_stage) >= STAGE_ORDER.index('confirmed')
                        ) if key == 'customs_import'
                        else STAGE_ORDER.index(s.freight_stage) >= STAGE_ORDER.index('picked_up')
                    ),
                }
                for key, (ffile, fname, fstatus) in DOC_FIELDS.items()
            },
            'customs_required': s.freight_customs_required,
            'export_customs_required': s.freight_export_customs_required,
            'import_customs_required': s.freight_import_customs_required,
            'dg': {
                'hazardous': s.freight_is_hazardous, 'regulation': s.freight_dg_regulation or '',
                'signer': s.freight_dg_signer or '', 'cert': s.freight_dg_signer_cert or '',
                'cert_expiry': fields.Date.to_string(s.freight_dg_signer_cert_expiry) if s.freight_dg_signer_cert_expiry else '',
                'date': fields.Date.to_string(s.freight_dg_declaration_date) if s.freight_dg_declaration_date else '',
                'status': s.freight_dg_declaration_status, 'permit_hint': s.freight_permit_hint or '',
                'permits': [{'id': p.id, 'kind': p.kind, 'label': dict(p._fields['kind'].selection)[p.kind],
                             'number': p.number, 'expiry': fields.Date.to_string(p.expiry) if p.expiry else '',
                             'status': p.status} for p in s.freight_permit_ids],
            },
            'customs': {
                'by': s.freight_customs_by, 'broker_id': s.freight_broker_id.id or False,
                'broker': s.freight_broker_id.name or '', 'point': s.freight_clearance_point or '',
                'port_id': s.freight_clearance_port_id.id or False,
                'port_name': s.freight_clearance_port_id.display_name or '',
                'port_type': s.freight_clearance_port_id.port_type or '',
                'legacy_place': s.freight_clearance_name or '',
                'place': s.freight_clearance_port_id.display_name or s.freight_clearance_name or '', 'fee': s.freight_customs_fee,
                'cost': secret(self.env, s, 'freight_customs_cost'), 'margin': secret(self.env, s, 'freight_customs_margin'), 'margin_currency_id': s.currency_id.id,
                'cost_currency_id': (s.freight_customs_cost_currency_id or s.freight_budget_currency_id).id or False,
                'fee_currency_id': (s.freight_customs_fee_currency_id or s.currency_id).id,
                'label': s._freight_customs_label(),
            },
            'import_customs': {
                'by': s.freight_import_customs_by, 'broker_id': s.freight_import_broker_id.id or False,
                'broker': s.freight_import_broker_id.name or '', 'point': s.freight_import_clearance_point or '',
                'port_id': s.freight_import_clearance_port_id.id or False,
                'port_name': s.freight_import_clearance_port_id.display_name or '',
                'fee': s.freight_import_customs_fee,
                'fee_currency_id': (s.freight_import_customs_fee_currency_id or s.currency_id).id,
                'label': s._freight_import_customs_label(),
            },
            'options_choice': s._console_options_choice(),
            'required_docs': s.freight_docs_data or {},
            'docs_due_date': fields.Date.to_string(s.freight_docs_due_date) if s.freight_docs_due_date else '',
            'customer_docs': s._freight_customer_docs(),
            'docs_outstanding': s._freight_outstanding_customer_docs() if s.is_freight else [],
            'prepayment_blocker': s._freight_prepayment_blocker() or '',
            'can_see_cost': can_see_cost(self.env),
            'prepay_override': {
                # the reason, the name and the date are the Stock Manager's: stored on the record, not shown below
                'reason': s.sudo().freight_prepay_override_reason or '' if is_stock_manager else '',
                'by': s.sudo().freight_prepay_override_by.name or '' if is_stock_manager else '',
                'date': self._console_dt(s.sudo().freight_prepay_override_date) if is_stock_manager else '',
            } if s.freight_prepay_override else False,
            'billing': {
                'status': s.freight_billing_status,
                'currency_id': s.currency_id.id, 'quote_currency_id': (s.freight_budget_currency_id or s.currency_id).id,
                'cost': secret(self.env, s, 'freight_cost'),
                'price': s.freight_price,
                'margin': secret(self.env, s, 'freight_margin'),
                'order': {'id': order.id, 'name': order.name, 'state': order.state,
                          'amount': order.amount_untaxed, 'amount_total': order.amount_total, 'currency_id': order.currency_id.id,
                          'lines': self._console_order_lines(order)} if order else False,
                'invoices': [self._console_move(m) for m in invoices],
                'bills': [self._console_move(m) for m in bills],
                'customs_bills': [self._console_move(m) for m in customs_bills],
                'can_bill_broker': s.freight_customs_by == 'broker' and bool(s.freight_broker_id)
                                   and s.sudo().freight_customs_cost > 0 and not customs_bills,
                'can_bill_carrier': bool(s.freight_booked_quote_id) and not bills and not s.freight_leg_ids,
                'through': s._console_through_bill(),
                'invoice_blocker': s._freight_invoice_blocker() or '',
                'invoice_kind': s._freight_invoice_kind(),
                'payment_label': s._freight_payment_label(),
                'advance_invoiced': s._freight_advance_invoiced(),
                'advance_amount': order.currency_id.round(order.amount_total * s.freight_advance_percent / 100.0)
                if order and s._freight_payment_mode() == 'partial' else 0.0,
            },
            'steps_done': steps_done,
            'next_action': s._console_next_action(),
        }

    @api.model
    def _console_options_choice(self):
        """What the customer picked on the options page, for the quotes step."""
        self.ensure_one()
        quotes = self._freight_chosen_quotes()
        if not quotes:
            return False
        cards = self._freight_option_cards()
        key = self.freight_chosen_option or f'q{self.freight_chosen_quote_id.id}'
        index = next((i for i, c in enumerate(cards) if c.key == key), None)
        return {
            'quote_id': quotes[:1].id, 'carrier': ", ".join(dict.fromkeys(quotes.partner_id.mapped('name'))),
            'letter': chr(65 + index) if index is not None else '',
            'by': self.freight_options_choice_by or '', 'note': self.freight_options_choice_note or '',
            'date': self._console_dt(self.freight_options_choice_date),
            'still_open': bool(quotes.filtered(lambda q: q.state in ('draft', 'sent'))),
            # the button "Select this carrier" shows while a chosen quote is open and not selected yet
            'can_select': bool(quotes.filtered(lambda q: q.state in ('draft', 'sent') and not q.freight_is_selected)),
        }

    @api.model
    def freight_console_options_link(self, shipment_id):
        """The page link of the shipping options, to paste in a message."""
        shipment = self._console_shipment(shipment_id)
        if not shipment._freight_option_cards():
            raise UserError(_("Enter a margin on at least one carrier quote before sharing the options."))
        shipment._freight_sync_handling_surcharges()
        return shipment._freight_options_link()

    def _console_quote(self, q):
        return {
            'chosen': q in q.freight_shipment_id._freight_chosen_quotes(),
            'selected': q.freight_is_selected,
            'id': q.id, 'name': q.name, 'carrier': q.partner_id.name, 'carrier_id': q.partner_id.id,
            'amount': q.amount_untaxed, 'currency_id': q.currency_id.id, 'amount_company': q.freight_amount_company,
            'rate_missing': q.freight_rate_missing, 'transit': q.freight_transit_days, 'rating': q.partner_id.freight_rating,
            'state': q.state, 'tag': q.freight_quote_tag or '', 'leg_id': q.freight_leg_id.id or False,
            # fit against the customer's ETA and budget (whole-shipment quotes only)
            'arrival': self._console_dt(q.freight_quote_arrival),
            'arrival_delay': q.freight_arrival_delay, 'arrival_late': q.freight_arrival_late,
            'budget_gap': q.freight_budget_gap if (not q.freight_leg_id and q.freight_customer_budget and q.amount_untaxed) else None,
            'over_budget': q.freight_over_budget,
            'sales_lead': q.freight_sales_lead_days, 'lead_time': q.freight_lead_time,
            'surcharge_total': q.freight_surcharge_total,
            'customer_total': q.freight_customer_price,
            'dg_acceptance': q.freight_dg_acceptance, 'dg_note': q.freight_dg_acceptance_note or '',
            'pay_now': q.freight_pay_now, 'pay_delivery': q.freight_pay_delivery,
            'margin': secret(self.env, q, 'freight_quote_margin'),
            'margin_currency_id': q.freight_quote_margin_currency_id.id or False,
            'margin_budget': secret(self.env, q, 'freight_quote_margin_budget'),
            'margin_pct': secret(self.env, q, 'freight_quote_margin_pct'),
            'budget_currency_id': q.freight_budget_currency_id.id or False,
        }

    def _console_options(self):
        """The ways to carry an intermodal shipment (see ``_freight_options``), for the console."""
        self.ensure_one()
        return [{
            'kind': o['kind'],
            'label': _("One carrier for the whole journey") if o['kind'] == 'through' else _("A carrier for each leg"),
            'cost': o['cost'], 'margin': o['margin'], 'complete': o['complete'], 'missing': o.get('missing', 0),
            'booked': o['booked'], 'best': o['best'], 'transit': o['transit'], 'selected': o['selected'],
            'carriers': ", ".join(dict.fromkeys(o['quotes'].partner_id.mapped('name'))),
        } for o in self._freight_options()]

    def _console_through_bill(self):
        """The carrier booked for the whole shipment (a quote without a leg) and its bills."""
        self.ensure_one()
        quote = self.freight_quote_ids.filtered(lambda q: not q.freight_leg_id and q.state == 'purchase')[:1]
        if not (self.freight_leg_ids and quote):
            return False
        bills = quote.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel')
        return {'quote_id': quote.id, 'carrier': quote.partner_id.name, 'cost': quote.amount_untaxed,
                'bills': [self._console_move(m) for m in bills], 'can_bill': not bills}

    def _console_legs(self):
        """The legs of an intermodal shipment, each with its own quotes, cost and carrier bill."""
        self.ensure_one()
        modes = dict(LEG_MODES)
        stages = dict(FREIGHT_STAGES)
        legs = []
        for leg in self.freight_leg_ids:
            quotes = leg.quote_ids.sorted(lambda q: (q.state == 'cancel', q.freight_amount_company or 0))
            booked = leg.booked_quote_id
            own = booked if booked.freight_leg_id == leg else booked.browse()  # a whole-shipment booking is billed once
            bills = own.invoice_ids.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel')
            next_stage = leg._freight_next_stage()
            legs.append({
                'id': leg.id, 'name': leg.name, 'sequence': leg.sequence,
                'mode': leg.mode, 'mode_label': modes.get(leg.mode, ''),
                'carrier': self._console_partner(leg.carrier_id),
                'tracking_ref': leg.tracking_ref or '', 'ref_label': leg.ref_label,
                'origin': self._console_partner(leg.origin_id),
                'destination': self._console_partner(leg.dest_id),
                'origin_place': leg.origin_place or '', 'dest_place': leg.dest_place or '',
                'route': leg.route or '', 'same_place_warning': leg.same_place_warning or '',
                'planned_start': self._console_dt(leg.planned_start),
                'planned_end': self._console_dt(leg.planned_end),
                'date_start': self._console_dt(leg.date_start),
                'date_end': self._console_dt(leg.date_end),
                'stage': leg.stage, 'stage_label': stages[leg.stage],
                'is_current': leg.is_current,
                'cost': secret(self.env, leg, 'cost'),
                'booked': bool(booked), 'booked_quote_id': own.id or False,
                'through_booked': bool(booked) and not own,
                'quotes': [self._console_quote(q) for q in quotes],
                'quote_min': min([q.freight_amount_company for q in quotes if q.state != 'cancel' and q.amount_untaxed > 0],
                                 default=0.0),
                'next_stage': next_stage or False,
                'next_label': stages.get(next_stage, '') if next_stage else '',
                'blocked_by': leg._previous_legs_pending()[:1].name or '',
                'bills': [self._console_move(m) for m in bills],
                'can_bill': bool(own) and not bills,
                'editable': leg.stage in ('draft', 'quoting') and not booked and not leg.picking_id.freight_route_locked,
            })
        return legs

    @api.model
    def _console_move(self, move):
        return {
            'id': move.id, 'name': move.name if move.name not in ('/', False) else _("Draft"), 'partner': move.partner_id.name,
            'type': move.move_type, 'state': move.state, 'payment_state': move.payment_state,
            'amount': move.amount_total, 'residual': move.amount_residual,
            'date': fields.Date.to_string(move.invoice_date) if move.invoice_date else False,
            'variance': secret(self.env, move, 'freight_bill_variance'),
        }

    def _console_next_action(self):
        """The single most useful next step, shown as a call to action."""
        self.ensure_one()
        s = self
        if s.state == 'cancel':
            return False
        if not (s.owner_id and s.pickup_partner_id and s.partner_id):
            return {'step': 'details', 'label': _("Complete pickup & delivery details")}
        if not s.move_ids:
            return {'step': 'cargo', 'label': _("Add the cargo to ship")}
        if s.freight_mode == 'intermodal' and not s.freight_leg_ids:
            return {'step': 'legs', 'label': _("Plan the legs of the journey")}
        # 1. rates first: get prices and select one (every leg, on an intermodal shipment) for the customer
        if s.freight_leg_ids and not s.freight_fully_selected:
            best = next((o for o in s._console_options() if o['best']), None)
            if best:
                return {'step': 'quotes', 'label': _("Select the best offer: %(offer)s (%(cost)s)",
                                                     offer=best['label'], cost=s.currency_id.format(best['cost']))}
            open_legs = s.freight_leg_ids.filtered(lambda line: not (line.selected_quote_id or line.booked_quote_id))
            leg = open_legs[:1]
            live = leg.quote_ids.filtered(lambda q: q.state != 'cancel')
            if not live:
                return {'step': 'quotes', 'label': _("Request carrier quotes for %s", leg.name),
                        'method': 'freight_console_request_quotes'}
            if not live.filtered(lambda q: q.state in ('draft', 'sent') and q.amount_untaxed > 0):
                return {'step': 'quotes', 'label': _("Wait for carrier prices for %s", leg.name)}
            return {'step': 'quotes', 'label': _("Compare quotes and select a carrier rate for %s", leg.name)}
        if s.freight_stage in ('draft', 'quoting') and not s.freight_fully_selected and not s.freight_leg_ids:
            if not s.freight_quote_ids:
                return {'step': 'quotes', 'label': _("Request carrier quotes"), 'method': 'freight_console_request_quotes'}
            if not s.freight_quote_ids.filtered(lambda q: q.state in ('draft', 'sent') and q.amount_untaxed > 0):
                return {'step': 'quotes', 'label': _("Wait for carrier prices")}
            return {'step': 'quotes', 'label': _("Compare quotes and select a carrier rate")}
        # 2. then quote the customer from the selected cost, and get their OK; the carrier is booked after it
        if s.freight_fully_selected and s.freight_stage != 'delivered':
            order = s.freight_sale_id.sudo()
            if not order:
                return {'step': 'quotes', 'label': _("Create the customer quotation")}
            if order.state == 'draft':
                return {'step': 'quotes', 'label': _("Send the quotation to the customer")}
            if order.state == 'sent':
                return {'step': 'quotes', 'label': _("Get the customer's OK on the quotation"),
                        'method': 'freight_console_confirm_order'}
            if order.state in ('sale', 'done') and not s.freight_fully_booked:
                return {'step': 'quotes', 'label': _("Book the carrier: the customer accepted"),
                        'method': 'freight_console_book_option'}
        if s.freight_billing_status in ('to_quote', 'to_invoice') and s._freight_payment_mode() != 'delivery' \
                and s.freight_invoice_ready:
            return {'step': 'billing', 'label': s._freight_invoice_label(), 'method': 'freight_console_invoice'}
        if s.freight_leg_ids and s.freight_stage != 'delivered':
            leg = s._freight_current_leg()
            nxt = leg._freight_next_stage()
            if nxt:
                label = dict(FREIGHT_STAGES)[nxt]
                return {'step': 'dispatch', 'label': _("%(leg)s: mark %(stage)s", leg=leg.name, stage=label.lower()),
                        'stage': nxt}
        next_stage = {
            'booked': ('confirmed', _("Mark carrier confirmed")),
            'confirmed': ('picked_up', _("Mark picked up")),
            'picked_up': ('in_transit', _("Mark in transit")),
            'in_transit': ('out_for_delivery', _("Mark out for delivery")),
            'out_for_delivery': ('delivered', _("Mark delivered")),
        }.get(s.freight_stage)
        if next_stage:
            return {'step': 'dispatch', 'label': next_stage[1], 'stage': next_stage[0]}
        if s.freight_pod_status != 'done':
            return {'step': 'documents', 'label': _("Upload the proof of delivery")}
        if s.freight_billing_status in ('to_quote', 'to_invoice') and s.freight_invoice_ready:
            return {'step': 'billing', 'label': s._freight_invoice_label(), 'method': 'freight_console_invoice'}
        if not s.freight_invoice_ids.filtered(lambda m: m.move_type == 'in_invoice' and m.state != 'cancel'
                                              and not m.freight_customs_bill):
            return {'step': 'billing', 'label': _("Record the carrier bill")}
        return {'step': 'billing', 'label': _("Follow up payments"), 'done': s.freight_billing_status == 'paid'}

    # ------------------------------------------------------------------
    # shipment create / update (stock.picking + stock.move)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_save(self, shipment_id, vals):
        """Create (shipment_id falsy) or update a shipment and its cargo lines."""
        header = {}
        mapping = {'customer_id': 'owner_id', 'pickup_id': 'pickup_partner_id', 'delivery_id': 'partner_id',
                   'carrier_id': 'freight_carrier_id'}
        for key, field in mapping.items():
            if key in vals:
                header[field] = vals[key] or False
        if 'mode' in vals:
            header['freight_mode'] = vals['mode']
        if 'direction' in vals:
            header['freight_direction'] = vals['direction'] if vals['direction'] in ('export', 'import') else False
        for key, field in (('pickup_contact', 'freight_pickup_contact'), ('pickup_phone', 'freight_pickup_phone'),
                           ('delivery_contact', 'freight_delivery_contact'), ('delivery_phone', 'freight_delivery_phone')):
            if key in vals:
                header[field] = (vals[key] or '').strip() or False
        if vals.get('pickup_mode') in ('collect', 'dropoff'):
            header['freight_pickup_mode'] = vals['pickup_mode']
        if vals.get('customs_by') in ('own', 'broker', 'client'):
            header['freight_customs_by'] = vals['customs_by']
        if 'broker_id' in vals:
            header['freight_broker_id'] = int(vals['broker_id']) if vals['broker_id'] else False
        if header.get('freight_customs_by') == 'client':
            header['freight_broker_id'] = False  # the customer's own broker is not recorded
        if vals.get('clearance_point') is not None and 'clearance_point' in vals:
            header['freight_clearance_point'] = vals['clearance_point'] or False
        if 'clearance_port_id' in vals:
            header['freight_clearance_port_id'] = int(vals['clearance_port_id']) if vals['clearance_port_id'] else False
        if 'clearance_name' in vals:
            header['freight_clearance_name'] = vals['clearance_name'] or False
        if vals.get('customs_fee_currency_id'):
            header['freight_customs_fee_currency_id'] = int(vals['customs_fee_currency_id'])
        if vals.get('customs_cost_currency_id'):
            header['freight_customs_cost_currency_id'] = int(vals['customs_cost_currency_id'])
        elif header.get('freight_broker_id'):
            broker = self.env['res.partner'].browse(header['freight_broker_id'])
            if broker.property_purchase_currency_id and not (shipment_id and self._console_shipment(shipment_id).freight_customs_cost_currency_id):
                header['freight_customs_cost_currency_id'] = broker.property_purchase_currency_id.id
        for key, field in (('customs_fee', 'freight_customs_fee'), ('customs_cost', 'freight_customs_cost')):
            if key in vals:
                header[field] = max(self._console_float(vals[key]), 0.0)
        if vals.get('import_customs_by') in ('own', 'broker', 'client'):
            header['freight_import_customs_by'] = vals['import_customs_by']
        if 'import_broker_id' in vals:
            header['freight_import_broker_id'] = int(vals['import_broker_id']) if vals['import_broker_id'] else False
        if header.get('freight_import_customs_by') == 'client':
            header['freight_import_broker_id'] = False
        if 'import_clearance_point' in vals:
            header['freight_import_clearance_point'] = vals['import_clearance_point'] or False
        if 'import_clearance_port_id' in vals:
            header['freight_import_clearance_port_id'] = (
                int(vals['import_clearance_port_id']) if vals['import_clearance_port_id'] else False)
        if vals.get('import_customs_fee_currency_id'):
            header['freight_import_customs_fee_currency_id'] = int(vals['import_customs_fee_currency_id'])
        if 'import_customs_fee' in vals:
            header['freight_import_customs_fee'] = max(self._console_float(vals['import_customs_fee']), 0.0)
        if vals.get('payment_option') in ('now', 'partial', 'delivery'):
            header['freight_payment_option'] = vals['payment_option']
        if 'advance_percent' in vals:
            header['freight_advance_percent'] = min(max(self._console_float(vals['advance_percent']), 0.0), 100.0)
        if vals.get('delivery_mode') in ('deliver', 'collect'):
            header['freight_delivery_mode'] = vals['delivery_mode']
        for key, field in (('pickup_date', 'scheduled_date'), ('eta', 'freight_eta')):
            if key in vals:
                header[field] = self._console_parse_dt(vals[key])
        if 'customer_budget' in vals:
            header['freight_customer_budget'] = max(self._console_float(vals['customer_budget']), 0.0)
        new_currency = False
        if vals.get('budget_currency_id'):
            currency = self.env['res.currency'].browse(int(vals['budget_currency_id'])).exists()
            if currency:
                new_currency = currency
                if not shipment_id:
                    header['freight_budget_currency_id'] = currency.id
        for key, field in (('tracking_ref', 'freight_tracking_ref'),):
            if key in vals:
                header[field] = vals[key] or False
        if 'instructions' in vals:
            html = vals['instructions'] or ''
            header['note'] = False if is_html_empty(html) else html  # sanitized by the Html field

        # the exact address of the pickup / consignee, typed on the route step: kept on that contact
        current = self._console_shipment(shipment_id) if shipment_id else self.browse()
        route_locked = bool(current and (current.freight_stage not in ('draft', 'quoting') or current.state in ('done', 'cancel')))
        if route_locked:
            locked_fields = {
                'owner_id', 'pickup_partner_id', 'partner_id', 'freight_mode',
                'freight_pickup_mode', 'freight_delivery_mode', 'scheduled_date', 'freight_eta',
                'freight_customs_by', 'freight_broker_id', 'freight_clearance_point', 'freight_clearance_port_id', 'freight_clearance_name',
                'freight_import_customs_by', 'freight_import_broker_id', 'freight_import_clearance_point',
                'freight_import_clearance_port_id',
            }
            for f in locked_fields:
                header.pop(f, None)
        else:
            if current and current.freight_route_locked:  # the route waits for the manager's approval to change
                for f in ('pickup_partner_id', 'partner_id', 'freight_mode'):
                    header.pop(f, None)
            for addr_key, field, id_key in (('pickup_addr', 'pickup_partner_id', 'pickup_id'),
                                            ('delivery_addr', 'partner_id', 'delivery_id')):
                if vals.get(addr_key) and not (current and current.freight_route_locked):
                    partner_id = vals.get(id_key) or current[field].id
                    if partner_id:
                        self._console_write_address(self.env['res.partner'].browse(int(partner_id)), vals[addr_key])
        if shipment_id:
            shipment = current
            if new_currency and new_currency != shipment.freight_budget_currency_id:
                # the quotation and surcharges are converted; the budget the customer gave keeps its number
                shipment.action_freight_set_quote_currency(new_currency.id)
            if header:
                shipment.write(header)
        else:
            if not header.get('owner_id'):
                raise UserError(_("Select the customer of the shipment."))
            Picking = self.with_context(freight_shipment=True)
            header['picking_type_id'] = Picking._get_freight_picking_type().id
            shipment = Picking.create(header)
        if 'cargo' in vals:
            shipment._console_sync_cargo(vals['cargo'])
            if vals.get('lock_cargo'):
                shipment._freight_relock_cargo()
            # new moves default to "now": keep the pickup date the user chose
            if header.get('scheduled_date') and shipment.state not in ('done', 'cancel'):
                shipment.scheduled_date = header['scheduled_date']
            shipment._freight_sync_handling_surcharges()  # the weight may have changed
        if 'pickup_mode' in vals or 'delivery_mode' in vals:
            shipment._freight_check_exact_addresses()
        return shipment.id

    @api.model
    def _console_write_address(self, partner, addr):
        """Store the typed address on the contact; locate it on the map so the distance can be worked out."""
        data = {key: (addr.get(key) or '').strip() or False for key in ('street', 'street2', 'city', 'zip')}
        data['country_id'] = int(addr['country_id']) if addr.get('country_id') else False
        changed = any((partner[key] or False) != value for key, value in data.items() if key != 'country_id') \
            or partner.country_id.id != data['country_id']
        if not changed:
            return
        partner.write(data)
        try:
            with self.env.cr.savepoint():
                partner.geo_localize()
        except Exception:  # noqa: BLE001 - offline or no provider: the charge falls back to weight only
            pass

    def _console_cargo_lock(self):
        """The lock of the cargo, and what the user can do about it."""
        self.ensure_one()
        pending = self.freight_cargo_pending_id
        open_request = self.freight_cargo_open_id
        user = self.env.user
        return {
            'locked': self.freight_cargo_locked,
            'by': self.freight_cargo_locked_by.name or '',
            'date': self._console_dt(self.freight_cargo_locked_date) if self.freight_cargo_locked_date else '',
            'hard_stop': self.freight_cargo_hard_stop,
            'manager': self.freight_cargo_is_manager,
            'can_request': bool(self.freight_cargo_locked and not pending and not self.freight_cargo_hard_stop
                                and self.state not in ('done', 'cancel')),
            'pending': {'id': pending.id, 'by': pending.requested_by.name,
                        'reason': dict(pending._fields['reason'].selection)[pending.reason], 'note': pending.note,
                        'date': self._console_dt(pending.request_date), 'mine': pending.requested_by == user,
                        } if pending else False,
            'open': bool(open_request),
            'changed': self.freight_cargo_changed,
        }

    def _console_route_lock(self):
        """The lock of the route, and what the user can do about it (the same as for the cargo)."""
        self.ensure_one()
        pending = self.freight_route_pending_id
        user = self.env.user
        return {
            'locked': self.freight_route_locked,
            'by': self.freight_route_locked_by.name or '',
            'date': self._console_dt(self.freight_route_locked_date) if self.freight_route_locked_date else '',
            'hard_stop': self.freight_cargo_hard_stop,
            'manager': self.freight_cargo_is_manager,
            'can_request': bool(self.freight_route_locked and not pending and not self.freight_cargo_hard_stop
                                and self.state not in ('done', 'cancel')),
            'can_lock': bool(not self.freight_route_locked and self.state not in ('done', 'cancel')),
            'pending': {'id': pending.id, 'by': pending.requested_by.name,
                        'reason': dict(pending._fields['reason'].selection)[pending.reason], 'note': pending.note,
                        'date': self._console_dt(pending.request_date), 'mine': pending.requested_by == user,
                        } if pending else False,
            'open': bool(self.freight_route_open_id),
        }

    @api.model
    def freight_console_route_unlock_action(self, shipment_id, action):
        """The forms of the route unlock: ``request`` (and, for a manager, ``direct``) or ``reject``."""
        return self._console_shipment(shipment_id)._freight_unlock_form('route', action)

    @api.model
    def freight_console_route_approve(self, shipment_id):
        shipment = self._console_shipment(shipment_id)
        shipment.freight_route_pending_id.action_approve()
        return shipment.id

    @api.model
    def freight_console_route_lock(self, shipment_id):
        """Lock the route (again after an approved edit)."""
        shipment = self._console_shipment(shipment_id)
        shipment._freight_relock_route()
        return shipment.id

    @api.model
    def freight_console_cargo_unlock_action(self, shipment_id, action):
        """The forms of the unlock: ``request`` (and, for a manager, ``direct``) or ``reject``."""
        shipment = self._console_shipment(shipment_id)
        return shipment.action_freight_cargo_unlock_form(action)

    @api.model
    def freight_console_cargo_approve(self, shipment_id):
        shipment = self._console_shipment(shipment_id)
        shipment.freight_cargo_pending_id.action_approve()
        return shipment.id

    def _console_sync_cargo(self, lines):
        self.ensure_one()
        if self.state in ('done', 'cancel'):
            raise UserError(_("Cargo of a delivered or cancelled shipment can no longer change."))
        if self.freight_cargo_hard_stop:
            raise UserError(_("Cancel the confirmed order/booking before changing cargo."))
        if self.freight_cargo_locked:
            raise UserError(_("The cargo is locked. Ask the sales manager to approve an unlock before changing it."))
        keep = self.env['stock.move']
        for line in lines:
            if not line.get('product_id'):
                continue
            qty = self._console_float(line.get('qty')) or 1.0
            move_vals = {
                'product_uom_qty': qty,
                'freight_package_type_id': line.get('package_type_id') or False,
                'freight_weight': self._console_float(line.get('weight')),
                'freight_volume': self._console_float(line.get('volume')),
                'freight_measured': bool(line.get('measured')),
            }
            move = self.move_ids.filtered(lambda m: m.id == line.get('id'))
            if move:
                if move.product_id.id != int(line['product_id']):
                    move_vals['product_id'] = int(line['product_id'])
                move.write(move_vals)
            else:
                product = self.env['product.product'].browse(int(line['product_id']))
                move = self.env['stock.move'].create({
                    **move_vals,
                    'product_id': product.id,
                    'uom_id': product.uom_id.id,
                    'picking_id': self.id,
                    'location_id': self.location_id.id,
                    'location_dest_id': self.location_dest_id.id,
                    'partner_id': self.partner_id.id,
                    'company_id': self.company_id.id,
                    'date': self.scheduled_date,
                })
                if self.state not in ('draft',):
                    move._action_confirm()
            if line.get('description'):
                move.description_picking = line['description']
            keep |= move
        removed = self.move_ids.filtered(lambda m: m.state != 'cancel') - keep
        if removed:
            removed._action_cancel()
            removed.filtered(lambda m: m.state in ('draft', 'cancel')).unlink()

    # ------------------------------------------------------------------
    # quotes (purchase.order)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_carrier_options(self, shipment_id, leg_id=None, through=False):
        """Who can be asked for a quote: one section per leg (or the shipment, or the whole journey)."""
        shipment = self._console_shipment(shipment_id)
        leg = self._console_leg(shipment, leg_id) if leg_id else None
        sections = []
        for label, section_leg, section_through in self.env['freight.quote.request.wizard']._sections(
                shipment, leg, bool(through)):
            carriers = []
            for item in shipment._freight_carrier_candidates(section_leg, through=section_through):
                carrier = item['carrier']
                status = 'asked' if item['asked'] else 'eligible' if item['eligible'] else 'excluded'
                carriers.append({
                    'id': carrier.id, 'name': carrier.name, 'preferred': item['preferred'],
                    'rating': carrier.freight_rating,
                    'coverage_ok': item['coverage_ok'], 'can_select': item['coverage_ok'] and not item['asked'],
                    'status': status, 'no_mode': item['no_mode'], 'locked': item['locked'] and not item['asked'],
                    'dg_locked': item['dg_locked'] and not item['asked'],
                    'override_allowed': self._console_can_override(item),
                    'reasons': [_("Already has a quote request")] if item['asked'] else item['reasons'],
                    'warnings': item['warnings'],
                    # the whole-journey request is optional: it is never ticked for you
                    'selected': status == 'eligible' and item['coverage_ok'] and not section_through,
                    'override': False,
                })
            sections.append({'key': f"{section_leg.id or 0}-{int(section_through)}", 'label': label,
                             'leg_id': section_leg.id or False, 'through': section_through, 'carriers': carriers})
        return {'sections': sections, 'min_rating': self.env['res.partner']._freight_min_rating(),
                'can_override': self.env.user.has_group('stock.group_stock_manager')
                or self.env.user.has_group(DG_MANAGER_GROUP)}

    @api.model
    def _console_can_override(self, item):
        """May the current user override this locked carrier? Dangerous goods need a DG manager."""
        user = self.env.user
        if item['dg_locked']:
            return user.has_group(DG_MANAGER_GROUP)
        return user.has_group('stock.group_stock_manager') or user.has_group(DG_MANAGER_GROUP)

    @api.model
    def freight_console_send_requests(self, shipment_id, selections):
        """Send the quote requests chosen in the console: ``[{leg_id, carrier_ids, override_ids}]``."""
        shipment = self._console_shipment(shipment_id)
        Partner = self.env['res.partner']
        orders = self.env['purchase.order']
        if not any(sel.get('carrier_ids') for sel in selections):
            raise UserError(_("Select at least one carrier to ask."))
        for sel in selections:
            if not sel.get('carrier_ids'):
                continue
            leg = self._console_leg(shipment, sel['leg_id']) if sel.get('leg_id') else self.env['freight.leg']
            orders |= shipment._freight_request_quotes(
                leg, Partner.browse(sel['carrier_ids']), overrides=Partner.browse(sel.get('override_ids') or []))
        if not orders:
            raise UserError(_("Every selected carrier already has a quote request."))
        return shipment.id

    @api.model
    def freight_console_request_quotes(self, shipment_id, leg_id=None, through=False):
        """Ask the eligible carriers for a price (for a leg, the whole journey or the shipment)."""
        shipment = self._console_shipment(shipment_id)
        if through:
            if not shipment._freight_request_quotes():
                raise UserError(_("Every carrier already has a request for the whole shipment."))
        elif leg_id:
            self._console_leg(shipment, leg_id).action_request_quotes()
        else:
            shipment.action_freight_request_quotes()
        return shipment.id

    @api.model
    def freight_console_add_quote(self, shipment_id, carrier_id, amount, transit_days=0, leg_id=None, through=False):
        """Record a quote received by phone or e-mail."""
        shipment = self._console_shipment(shipment_id)
        leg = self._console_leg(shipment, leg_id) if leg_id else self.env['freight.leg']
        if shipment.freight_leg_ids and not leg and not through:
            raise UserError(_("Choose the leg this quote is for, or record it for the whole shipment."))
        if not carrier_id:
            raise UserError(_("Select a carrier."))
        carrier = self.env['res.partner'].browse(int(carrier_id))
        shipment._freight_check_coverage(carrier, leg, through=bool(through) or None)
        if not carrier.is_freight_carrier:
            carrier.is_freight_carrier = True
        PurchaseOrder = self.env['purchase.order']
        order = PurchaseOrder.create(PurchaseOrder._freight_quote_values(shipment, carrier, leg))
        order.write({'freight_quote_amount': self._console_float(amount),
                     'freight_transit_days': int(transit_days or 0)})
        if leg:
            if leg.stage == 'draft':
                leg.stage = 'quoting'
        elif shipment.freight_leg_ids:
            shipment.freight_leg_ids.filtered(lambda line: line.stage == 'draft').write({'stage': 'quoting'})
        elif shipment.freight_stage == 'draft':
            shipment.freight_stage = 'quoting'
        return shipment.id

    @api.model
    def freight_console_book_option(self, shipment_id, kind=None):
        """Book the whole-shipment offer, the leg-by-leg offers, or (kind empty) the one with the best margin."""
        self._console_shipment(shipment_id).action_freight_book_option(kind)
        return int(shipment_id)

    @api.model
    def freight_console_update_quote(self, quote_id, amount, transit_days=None, margin=None, margin_pct=None,
                                     sales_lead=None, currency_id=None, margin_currency_id=None):
        """Change an open quote. What is None is left as it is: the edit row sends the carrier's price and
        transit days, the quote line sends the salesperson's margin and extra lead time."""
        order = self.env['purchase.order'].browse(int(quote_id)).exists()
        if not order or not order.freight_shipment_id:
            raise UserError(_("This quote no longer exists."))
        if order.state not in ('draft', 'sent'):
            raise UserError(_("Only open quotes can be changed."))
        vals = {}
        if currency_id and int(currency_id) != order.currency_id.id:
            currency = self.env['res.currency'].browse(int(currency_id)).exists()
            if currency:
                order.currency_id = currency  # the carrier quotes in its own currency
        vals['freight_quote_amount'] = self._console_float(amount)
        if transit_days is not None:
            vals['freight_transit_days'] = int(transit_days or 0)
        if margin_currency_id and int(margin_currency_id) != order.freight_quote_margin_currency_id.id \
                and self.env['res.currency'].browse(int(margin_currency_id)).exists():
            vals['freight_quote_margin_currency_id'] = int(margin_currency_id)
        if margin is not None:
            vals['freight_quote_margin'] = self._console_float(margin)
        if sales_lead is not None:
            vals['freight_sales_lead_days'] = max(int(sales_lead or 0), 0)
        order.write(vals)
        if margin_pct not in (None, False, ''):
            # a percentage typed on the line: the margin is that share of the cost
            order.freight_quote_margin_pct = self._console_float(margin_pct)
        return order.freight_shipment_id.id

    @api.model
    def freight_console_add_surcharge(self, shipment_id, product_id, amount, currency_id=None):
        """Add a surcharge for the customer, in the given currency."""
        shipment = self._console_shipment(shipment_id)
        if not product_id:
            raise UserError(_("Choose the surcharge (fuel, customs...)."))
        amount = self._console_float(amount)
        if amount <= 0:
            raise UserError(_("Enter the amount of the surcharge."))
        vals = {'product_id': int(product_id), 'amount': amount}
        if currency_id and self.env['res.currency'].browse(int(currency_id)).exists():
            vals['currency_id'] = int(currency_id)
        shipment.freight_surcharge_ids = [fields.Command.create(vals)]
        return shipment.id

    @api.model
    def freight_console_remove_surcharge(self, surcharge_id):
        """Remove a surcharge added by hand."""
        line = self.env['freight.surcharge'].browse(int(surcharge_id)).exists()
        shipment = line.picking_id
        line.unlink()
        return shipment.id

    @api.model
    def freight_console_book_quote(self, quote_id):
        """Book the carrier of this quote."""
        order = self.env['purchase.order'].browse(int(quote_id)).exists()
        if not order:
            raise UserError(_("This quote no longer exists."))
        if order.state in ('draft', 'sent') and not (order.freight_shipment_id._freight_accepted()
                                                     or order.freight_shipment_id.sudo().freight_book_override):
            order.action_freight_select()  # the carrier is booked once the customer accepts
        else:
            order.action_freight_book()
        return order.freight_shipment_id.id

    @api.model
    def freight_console_select_quote(self, quote_id):
        """Offer the carrier of this quote to the customer (nothing is confirmed with the carrier yet)."""
        order = self.env['purchase.order'].browse(int(quote_id)).exists()
        if not order:
            raise UserError(_("This quote no longer exists."))
        order.action_freight_select()
        return order.freight_shipment_id.id

    @api.model
    def freight_console_select_chosen(self, shipment_id):
        """Select the carrier(s) of the option the customer chose on the options page."""
        shipment = self._console_shipment(shipment_id)
        quotes = shipment._freight_chosen_quotes().filtered(
            lambda q: q.state in ('draft', 'sent') and not q.freight_is_selected)
        if not quotes:
            raise UserError(_("There is no open quote of the customer's choice to select."))
        for quote in quotes:
            quote.action_freight_select()
        return shipment.id

    @api.model
    def freight_console_cancel_quote(self, quote_id):
        """Cancel a quote that is still open."""
        order = self.env['purchase.order'].browse(int(quote_id)).exists()
        if order.state in ('draft', 'sent'):
            order.button_cancel()
        return order.freight_shipment_id.id

    # ------------------------------------------------------------------
    # legs (freight.leg of an intermodal shipment)
    # ------------------------------------------------------------------
    @api.model
    def _console_leg(self, shipment, leg_id):
        leg = self.env['freight.leg'].browse(int(leg_id)).exists()
        if not leg or leg.picking_id != shipment:
            raise UserError(_("This leg no longer exists."))
        return leg

    @api.model
    def _console_leg_vals(self, vals):
        mapping = {'mode': 'mode', 'origin_id': 'origin_id', 'dest_id': 'dest_id', 'tracking_ref': 'tracking_ref',
                   'carrier_id': 'carrier_id'}
        mapping.update(origin_place='origin_place', dest_place='dest_place')
        leg_vals = {field: vals[key] or False for key, field in mapping.items() if key in vals}
        # a place picked on the map also gives the partner at that place (unless one was chosen)
        for side, partner_field in (('origin', 'origin_id'), ('dest', 'dest_id')):
            place = vals.get(f'{side}_place_data')
            if place and not vals.get(partner_field):
                partner = self.env['res.partner']._freight_partner_from_place(place)
                if partner:
                    leg_vals[partner_field] = partner.id
                    leg_vals[f'{side}_place'] = place.get('label') or place.get('name')
        for key, field in (('planned_start', 'planned_start'), ('planned_end', 'planned_end')):
            if key in vals:
                leg_vals[field] = self._console_parse_dt(vals[key])
        return leg_vals

    @api.model
    def freight_console_save_leg(self, shipment_id, leg_id, vals):
        """Add (leg_id falsy) or update a leg of an intermodal shipment."""
        shipment = self._console_shipment(shipment_id)
        leg_vals = self._console_leg_vals(vals)
        if leg_id:
            leg = self._console_leg(shipment, leg_id)
            if 'carrier_id' in leg_vals and leg.booked_quote_id:  # a booked quote decides the carrier
                leg_vals.pop('carrier_id')
            leg.write(leg_vals)
        else:
            if shipment.freight_mode != 'intermodal':
                raise UserError(_("Only an intermodal shipment has legs."))
            self.env['freight.leg'].create(dict(leg_vals, picking_id=shipment.id))
        return shipment.id

    @api.model
    def freight_console_remove_leg(self, shipment_id, leg_id):
        """Remove a leg that is not booked yet."""
        self._console_leg(self._console_shipment(shipment_id), leg_id).unlink()
        return int(shipment_id)

    @api.model
    def freight_console_leg_stage(self, shipment_id, leg_id, stage=None):
        """Move a leg to the given stage, or to its next one."""
        shipment = self._console_shipment(shipment_id)
        leg = self._console_leg(shipment, leg_id)
        if stage:
            leg.action_set_stage(stage)
        else:
            leg.action_advance()
        return shipment.id

    # ------------------------------------------------------------------
    # dispatch
    # ------------------------------------------------------------------
    @api.model
    def freight_console_set_stage(self, shipment_id, stage):
        """Move the shipment (or the leg it is on) to a stage, under the same rules as the form."""
        shipment = self._console_shipment(shipment_id)
        if stage not in STAGE_ORDER:
            raise UserError(_("Unknown stage."))
        # the rules (next step only, carrier booked, customer accepted, customs, payment) live in the shipment's
        # write() and the legs' own check: the console goes through the same ones as the form
        shipment._freight_set_stage(stage)  # with legs: moves the leg the cargo is on
        return shipment.id

    @api.model
    def freight_console_cancel(self, shipment_id):
        """Cancel the shipment and its open quotes."""
        shipment = self._console_shipment(shipment_id)
        if shipment.state == 'done':
            raise UserError(_("A delivered shipment cannot be cancelled."))
        shipment.freight_quote_ids.filtered(lambda q: q.state in ('draft', 'sent')).button_cancel()
        shipment.action_cancel()
        return shipment.id

    # ------------------------------------------------------------------
    # documents (binary fields -> ir.attachment)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_upload(self, shipment_id, kind, filename, data):
        """Upload or clear one of the shipment's own documents (bill of lading, proof of delivery, customs)."""
        shipment = self._console_shipment(shipment_id)
        if kind not in DOC_FIELDS:
            raise UserError(_("Unknown document type."))
        ffile, fname, _fstatus = DOC_FIELDS[kind]
        shipment.write({ffile: data or False, fname: filename if data else False})
        if data:
            shipment.message_post(body=_("%(doc)s uploaded: %(file)s",
                                         doc=shipment._fields[ffile].string, file=filename))
        return shipment.id

    @api.model
    def freight_console_customer_doc_upload(self, shipment_id, kind, filename, data):
        """Validate and upload (or clear) a required customer document on the shipment."""
        shipment = self._console_shipment(shipment_id)
        if kind not in CUSTOMER_DOCS and kind not in CUSTOMS_REVIEWED:
            raise UserError(_("Unknown customer document type."))
        info = CUSTOMER_DOCS.get(kind) or TRACKING_DOCS[kind]
        if data:
            shipment._freight_validate_upload(filename, data)
            shipment.write({info['file']: data, info['filename']: filename})
            shipment.message_post(body=_(
                "Customer document uploaded: %(doc)s (%(file)s)",
                doc=str(info['label']), file=filename))
        else:
            shipment.write({info['file']: False, info['filename']: False})
            shipment.message_post(body=_(
                "Customer document removed: %(doc)s",
                doc=str(info['label'])))
        return shipment.id

    @api.model
    def freight_console_customer_doc_verify(self, shipment_id, kind, approved, reason=None):
        """Record verification or rejection of a customer document with chatter logging."""
        shipment = self._console_shipment(shipment_id)
        shipment.check_access('read')
        if kind not in CUSTOMER_DOCS and kind not in CUSTOMS_REVIEWED:
            raise UserError(_("Unknown customer document type."))
        info = CUSTOMER_DOCS.get(kind) or TRACKING_DOCS[kind]  # the customer's copy of the customs papers is reviewed too
        shipment._freight_check_can_verify(kind)
        if not shipment[info['file']]:
            raise UserError(_("Upload %(doc)s before verifying it.", doc=str(info['label'])))
        clean_reason = (reason or '').strip()
        if not approved and not clean_reason:
            raise UserError(_("Enter a reason for marking %(doc)s as not verified.", doc=str(info['label'])))
        Check = self.env['freight.document.check'].sudo()  # rights were checked above
        check = Check.search([('picking_id', '=', shipment.id), ('kind', '=', kind)], limit=1)
        vals = {
            'state': 'verified' if approved else 'rejected',
            'reason': False if approved else clean_reason,
            'user_id': self.env.uid,
            'date': fields.Datetime.now(),
        }
        if check:
            check.write(vals)
        else:
            Check.create(dict(vals, picking_id=shipment.id, kind=kind))
        # a verifier who only reads the shipment still writes to its chatter
        post = shipment.sudo().with_context(mail_post_autofollow=False)
        author = self.env.user.partner_id.id
        if approved:
            post.message_post(author_id=author, body=_(
                "Customer document verified: %(doc)s", doc=str(info['label'])))
        else:
            post.message_post(author_id=author, body=_(
                "Customer document not verified: %(doc)s — %(reason)s",
                doc=str(info['label']), reason=clean_reason))
            (check or Check.search([('picking_id', '=', shipment.id), ('kind', '=', kind)], limit=1)
             )._freight_notify_customer_rejected()
        return shipment.id

    # ------------------------------------------------------------------
    # billing (sale.order / account.move)
    # ------------------------------------------------------------------
    @api.model
    def freight_console_customer_quote(self, shipment_id, price):
        """Create or reprice the customer quotation from the booked cost."""
        shipment = self._console_shipment(shipment_id)
        price = self._console_float(price)
        line_haul = self.env.ref('freight_management_system.product_charge_line_haul')
        if not shipment.freight_sale_id:
            shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id
        if order.state not in ('draft', 'sent'):
            raise UserError(_("The customer order is already confirmed."))
        line = order.order_line.filtered(lambda rec: rec.product_id == line_haul)[:1]
        if line:
            line.price_unit = price
        shipment.sudo().freight_cargo_changed = False  # the prices were looked at again
        return shipment.id

    @api.model
    def freight_console_set_docs_due_date(self, shipment_id, due_date):
        """Update the customer documents due date on the shipment."""
        shipment = self._console_shipment(shipment_id)
        shipment.write({'freight_docs_due_date': fields.Date.to_date(due_date) if due_date else False})
        return shipment.id

    @api.model
    def freight_console_add_charge(self, shipment_id, product_id, price, qty=1):
        """Add a charge line to the customer quotation."""
        shipment = self._console_shipment(shipment_id)
        if not shipment.freight_sale_id:
            shipment.action_freight_create_customer_quote()
        order = shipment.freight_sale_id
        if order.state not in ('draft', 'sent'):
            raise UserError(_("The customer order is already confirmed."))
        order.order_line = [fields.Command.create({
            'product_id': int(product_id), 'product_uom_qty': self._console_float(qty) or 1.0,
            'price_unit': self._console_float(price)})]
        return shipment.id

    @api.model
    def freight_console_remove_charge(self, shipment_id, line_id):
        """Remove a charge line of the customer quotation."""
        shipment = self._console_shipment(shipment_id)
        line = shipment.freight_sale_id.order_line.filtered(lambda rec: rec.id == int(line_id))
        if line and shipment.freight_sale_id.state in ('draft', 'sent'):
            line.unlink()
        return shipment.id

    @api.model
    def freight_console_confirm_order(self, shipment_id):
        """The customer accepted: confirm the quotation (their documents are checked before the pickup)."""
        shipment = self._console_shipment(shipment_id)
        order = shipment.freight_sale_id
        if not order:
            raise UserError(_("Create the customer quote first."))
        if order.state in ('draft', 'sent'):
            order.action_confirm()
        return shipment.id

    @api.model
    def freight_console_invoice(self, shipment_id, post=True):
        """Create the customer invoice (the advance, the balance or the whole price) and post it."""
        shipment = self._console_shipment(shipment_id)
        shipment.action_freight_create_invoice()
        if post:
            shipment.freight_invoice_ids.filtered(
                lambda m: m.move_type == 'out_invoice' and m.state == 'draft').action_post()
        return shipment.id

    @api.model
    def freight_console_save_dg(self, shipment_id, vals):
        """The signed DG declaration: who signed, with which training certificate, and when."""
        shipment = self._console_shipment(shipment_id)
        data = {'freight_dg_signer': (vals.get('signer') or '').strip() or False,
                'freight_dg_signer_cert': (vals.get('cert') or '').strip() or False,
                'freight_dg_signer_cert_expiry': vals.get('cert_expiry') or False,
                'freight_dg_declaration_date': vals.get('date') or False}
        shipment.write(data)
        return shipment.id

    @api.model
    def freight_console_add_permit(self, shipment_id, kind, number, expiry=None):
        """Record a dangerous goods permit of the shipment."""
        shipment = self._console_shipment(shipment_id)
        if not (number or '').strip():
            raise UserError(_("Enter the permit number."))
        shipment.freight_permit_ids = [fields.Command.create(
            {'kind': kind or 'other', 'number': number.strip(), 'expiry': expiry or False})]
        return shipment.id

    @api.model
    def freight_console_remove_permit(self, permit_id):
        """Remove a dangerous goods permit."""
        permit = self.env['freight.dg.permit'].browse(int(permit_id)).exists()
        shipment = permit.picking_id
        permit.unlink()
        return shipment.id

    @api.model
    def freight_console_dg_acceptance(self, quote_id, status, note=''):
        """Record the carrier's answer on the dangerous cargo."""
        order = self.env['purchase.order'].browse(int(quote_id)).exists()
        order.action_freight_dg_set_acceptance(status, note)
        return order.freight_shipment_id.id

    @api.model
    def freight_console_broker_bill(self, shipment_id):
        """Create the customs broker's bill from the broker's cost."""
        shipment = self._console_shipment(shipment_id)
        shipment.action_freight_create_broker_bill()
        return shipment.id

    @api.model
    def freight_console_carrier_bill(self, shipment_id, amount=None, quote_id=None):
        """Create the carrier's bill (for a leg, the bill of that leg's booked quote)."""
        shipment = self._console_shipment(shipment_id)
        # an intermodal shipment has one bill per leg: say which booked quote it is for
        order = self.env['purchase.order'].browse(int(quote_id)).exists() if quote_id \
            else shipment.freight_booked_quote_id
        if order and order.freight_shipment_id != shipment:
            raise UserError(_("This quote belongs to another shipment."))
        if not order:
            raise UserError(_("Book a carrier first."))
        order.action_create_invoice()
        bill = order.invoice_ids.filtered(lambda m: m.state == 'draft')[:1]
        if bill:
            bill.write({'invoice_date': fields.Date.context_today(self), 'freight_shipment_id': shipment.id})
            if amount not in (None, '', False):
                extra = self._console_float(amount) - bill.amount_untaxed
                if extra:
                    detention = self.env.ref('freight_management_system.product_charge_detention')
                    bill.invoice_line_ids = [fields.Command.create({
                        'product_id': detention.id, 'name': _("Extra charges billed by carrier"),
                        'quantity': 1, 'price_unit': extra})]
        return shipment.id

    @api.model
    def freight_console_post_move(self, move_id):
        """Post a draft invoice or bill."""
        move = self.env['account.move'].browse(int(move_id)).exists()
        if move.state == 'draft':
            move.action_post()
        return move.freight_shipment_id.id

    @api.model
    def freight_console_pay_action(self, move_id):
        """Standard payment wizard for an invoice / bill."""
        move = self.env['account.move'].browse(int(move_id)).exists()
        if move.state != 'posted':
            raise UserError(_("Post the document before registering a payment."))
        return move.action_register_payment()
