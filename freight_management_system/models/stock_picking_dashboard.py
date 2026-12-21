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

from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models

from .freight_access import (
    GROUP_DOCUMENTATION,
    GROUP_HEAD,
    GROUP_TEAM_LEAD,
    can_see_cost,
    has_group,
    secret_sum,
)
from .stock_picking import ACTIVE_STAGES, FREIGHT_MODES, FREIGHT_STAGES

ON_TIME_GOAL = 90
PERIODS = ('month', 'quarter', 'year')
OPEN_STAGES = [s for s, _label in FREIGHT_STAGES if s != 'delivered']


class StockPicking(models.Model):
    """Data of the freight dashboard: counts, lanes, calendar and the loads that need attention."""
    _inherit = 'stock.picking'

    # ------------------------------------------------------------------
    # periods
    # ------------------------------------------------------------------
    @api.model
    def _dash_utc(self, day):
        """UTC (naive) start of a local calendar day."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)

    @api.model
    def _dash_period_start(self, period, day):
        if period == 'year':
            return day.replace(month=1, day=1)
        if period == 'quarter':
            return day.replace(month=(day.month - 1) // 3 * 3 + 1, day=1)
        return day.replace(day=1)

    @api.model
    def _dash_step(self, period):
        return {'year': relativedelta(years=1), 'quarter': relativedelta(months=3)}.get(period, relativedelta(months=1))

    @api.model
    def _dash_buckets(self, period, start):
        """Local-date buckets of one whole period: days, weeks or months."""
        end = start + self._dash_step(period)
        buckets = []
        if period == 'year':
            cursor = start
            while cursor < end:
                buckets.append((cursor, cursor + relativedelta(months=1)))
                cursor += relativedelta(months=1)
        else:
            size = 7 if period == 'quarter' else 1
            cursor = start
            while cursor < end:
                buckets.append((cursor, min(cursor + timedelta(days=size), end)))
                cursor += timedelta(days=size)
        return buckets

    # ------------------------------------------------------------------
    # aggregation
    # ------------------------------------------------------------------
    @staticmethod
    def _dash_on_time(load):
        return bool(load.freight_eta) and load.date_done <= load.freight_eta

    @api.model
    def _dash_totals(self, loads):
        timed = loads.filtered('freight_eta')
        revenue = sum(loads.mapped('freight_price'))
        margin = secret_sum(self.env, loads, 'freight_margin')
        on_time = len(timed.filtered(self._dash_on_time))
        return {
            'loads': len(loads),
            'revenue': revenue,
            'cost': (revenue - margin if revenue else secret_sum(self.env, loads, 'freight_cost')) if can_see_cost(self.env) else 0.0,
            'margin': margin,
            'margin_pct': round(margin / revenue * 100, 1) if revenue else None,
            'per_load': revenue / len(loads) if loads else None,
            'timed': len(timed),
            'on_time': round(on_time / len(timed) * 100) if timed else None,
        }

    @api.model
    def _dash_series(self, loads, period, start, upto):
        """Per-bucket totals; buckets starting after ``upto`` are future (None)."""
        series = []
        for b_start, b_end in self._dash_buckets(period, start):
            if b_start > upto:
                series.append({'start': fields.Date.to_string(b_start), 'future': True})
                continue
            lo, hi = self._dash_utc(b_start), self._dash_utc(b_end)
            totals = self._dash_totals(loads.filtered(lambda p: lo <= p.date_done < hi))
            totals.update({'start': fields.Date.to_string(b_start), 'partial': b_start <= upto < b_end})
            series.append(totals)
        return series

    @api.model
    def _dash_ranked(self, loads, key):
        groups = defaultdict(self.browse)
        for load in loads:
            k = key(load)
            if k:
                groups[k] |= load
        rows = []
        for k, group in groups.items():
            row = self._dash_totals(group)
            row['key'] = k
            row['cost'] = secret_sum(self.env, group, 'freight_cost')
            rows.append(row)
        return rows

    # ------------------------------------------------------------------
    # filters
    # ------------------------------------------------------------------
    @api.model
    def _dash_clean_filters(self, filters):
        filters = filters or {}
        modes = dict(FREIGHT_MODES)
        return {
            'modes': [m for m in filters.get('modes') or [] if m in modes],
            'customer_ids': [int(i) for i in filters.get('customer_ids') or []],
            'carrier_ids': [int(i) for i in filters.get('carrier_ids') or []],
            'origins': [str(c) for c in filters.get('origins') or [] if c],
            'destinations': [str(c) for c in filters.get('destinations') or [] if c],
            'product_ids': [int(i) for i in filters.get('product_ids') or []],
            'user_ids': [int(i) for i in filters.get('user_ids') or []],
            'scope': str(filters.get('scope') or ('mine' if filters.get('mine') else '')),
        }

    @api.model
    def _dash_filter_domain(self, filters, prefix=''):
        """Domain on stock.picking (or on a model linking to it, via ``prefix``)."""
        f = self._dash_clean_filters(filters)
        domain = []
        if f['modes']:
            domain.append((prefix + 'freight_mode', 'in', f['modes']))
        if f['customer_ids']:
            domain.append((prefix + 'owner_id.commercial_partner_id', 'in', f['customer_ids']))
        if f['carrier_ids']:
            domain.append((prefix + 'freight_carrier_id', 'in', f['carrier_ids']))
        if f['origins']:
            domain.append((prefix + 'pickup_partner_id.city', 'in', f['origins']))
        if f['destinations']:
            domain.append((prefix + 'partner_id.city', 'in', f['destinations']))
        if f['product_ids']:
            domain.append((prefix + 'move_ids.product_id', 'in', f['product_ids']))
        if f['user_ids']:
            domain.append((prefix + 'freight_sale_id.user_id', 'in', f['user_ids']))
        scope = self._dash_scope(f['scope'])
        if scope == 'mine':
            domain.append((prefix + 'user_id', '=', self.env.uid))
        elif scope == 'team':
            domain.append((prefix + 'user_id', 'in', self._dash_team_user_ids()))
        return domain

    @api.model
    def _dash_scopes(self):
        """The scopes this user may look at: own records, their sales team, the whole company."""
        if has_group(self.env, GROUP_HEAD) or self.env.user.has_group('base.group_system') \
                or has_group(self.env, GROUP_DOCUMENTATION):
            return ['mine', 'team', 'all']
        if has_group(self.env, GROUP_TEAM_LEAD):
            return ['mine', 'team']
        return ['mine']

    @api.model
    def _dash_scope(self, requested=''):
        """The scope in use: the one asked for if allowed, else the widest the user may see."""
        scopes = self._dash_scopes()
        return requested if requested in scopes else scopes[-1]

    @api.model
    def _dash_team_user_ids(self):
        """The user and everyone who shares a sales team with them (as member or leader)."""
        uid = self.env.uid
        teams = self.env['crm.team'].sudo().search(['|', ('user_id', '=', uid), ('member_ids', 'in', uid)])
        return list({uid, *teams.member_ids.ids, *teams.user_id.ids})

    @api.model
    def _dash_filter_options(self):
        """Choices of the filter bar, each with its number of freight loads (most used first)."""
        loads = [('is_freight', '=', True), ('state', '!=', 'cancel')]
        customers = self._read_group(loads + [('owner_id', '!=', False)], ['owner_id'], ['__count'])
        commercial = defaultdict(int)
        for partner, count in customers:
            commercial[partner.commercial_partner_id] += count
        carriers = self._read_group(loads + [('freight_carrier_id', '!=', False)], ['freight_carrier_id'], ['__count'])
        # cities, commodities and salespeople: counted over the loads themselves
        recent = self.search(loads, order='id desc', limit=5000)
        origins, destinations = defaultdict(int), defaultdict(int)
        products, users = defaultdict(int), defaultdict(int)
        for load in recent:
            if load.pickup_partner_id.city:
                origins[load.pickup_partner_id.city] += 1
            if load.partner_id.city:
                destinations[load.partner_id.city] += 1
            for product in load.move_ids.product_id:
                products[product] += 1
            if load.freight_sale_id.sudo().user_id:  # only the name of the salesperson, for the filter list
                users[load.freight_sale_id.sudo().user_id] += 1

        def ranked(counts, record=True):
            """The counts as rows, most frequent first."""
            rows = sorted(counts.items(), key=lambda r: (-r[1], r[0].display_name if record else r[0]))
            return [{'id': k.id if record else k, 'name': k.display_name if record else k, 'count': n} for k, n in rows]

        return {
            'origins': ranked(origins, record=False),
            'destinations': ranked(destinations, record=False),
            'products': ranked(products),
            'users': ranked(users),
            'modes': [{'id': k, 'name': v} for k, v in FREIGHT_MODES],
            'customers': [{'id': p.id, 'name': p.display_name, 'count': n}
                          for p, n in sorted(commercial.items(), key=lambda r: (-r[1], r[0].display_name or ''))],
            'carriers': [{'id': p.id, 'name': p.display_name, 'count': n}
                         for p, n in sorted(carriers, key=lambda r: (-r[1], r[0].display_name or ''))],
        }

    # ------------------------------------------------------------------
    # operational snapshot: open loads by stage
    # ------------------------------------------------------------------
    @api.model
    def _dash_pipeline(self, extra):
        loads = self.search([('is_freight', '=', True), ('state', '!=', 'cancel'),
                             ('freight_stage', 'in', OPEN_STAGES)] + extra)
        labels = dict(FREIGHT_STAGES)
        now = fields.Datetime.now()
        rows = []
        for stage in OPEN_STAGES:
            group = loads.filtered(lambda p, s=stage: p.freight_stage == s)
            rows.append({
                'stage': stage,
                'label': labels[stage],
                'loads': len(group),
                'value': sum(group.mapped('freight_price')),
                'late': len(group.filtered(lambda p: p.freight_stage in ACTIVE_STAGES and p.freight_eta and p.freight_eta < now)),
            })
        return {'rows': rows, 'total': len(loads), 'late': sum(r['late'] for r in rows)}

    @api.model
    def freight_dashboard_data(self, period='month', filters=None):
        """Everything the dashboard shows for a period and the chosen filters."""
        period = period if period in PERIODS else 'month'
        filters = self._dash_clean_filters(filters)
        extra = self._dash_filter_domain(filters)
        today = fields.Date.context_today(self)
        start = self._dash_period_start(period, today)
        prev_start = start - self._dash_step(period)
        elapsed = (today - start).days + 1
        prev_upto = min(prev_start + timedelta(days=elapsed - 1), start - timedelta(days=1))

        base = [('is_freight', '=', True), ('state', '!=', 'cancel'),
                ('freight_stage', '=', 'delivered'), ('date_done', '!=', False)] + extra
        span = self.search(base + [('date_done', '>=', self._dash_utc(prev_start)),
                                   ('date_done', '<', self._dash_utc(today + timedelta(days=1)))])
        lo, hi = self._dash_utc(start), self._dash_utc(today + timedelta(days=1))
        current = span.filtered(lambda p: lo <= p.date_done < hi)
        prev_hi = self._dash_utc(prev_upto + timedelta(days=1))
        prev_elapsed = span.filtered(lambda p: self._dash_utc(prev_start) <= p.date_done < prev_hi)
        prev_all = span.filtered(lambda p: p.date_done < lo)

        def lane_of(load):
            """The lane of a load: its origin and destination city."""
            origin = load.pickup_partner_id.city or load.pickup_partner_id.name
            dest = load.partner_id.city or load.partner_id.name
            return (origin, dest) if origin and dest else False

        lanes = self._dash_ranked(current, lane_of)
        for lane in lanes:
            lane['origin'], lane['destination'] = lane.pop('key')
        lanes.sort(key=lambda r: (-r['revenue'], -r['loads']))

        customers = self._dash_ranked(current, lambda p: p.owner_id.commercial_partner_id.name)
        for row in customers:
            row['name'] = row.pop('key')
        customers.sort(key=lambda r: (-r['revenue'], -r['loads']))

        carriers = self._dash_ranked(current, lambda p: p.freight_carrier_id)
        for row in carriers:
            partner = row.pop('key')
            row['id'], row['name'] = partner.id, partner.name
            row['low'] = row['timed'] >= 5 and row['on_time'] is not None and row['on_time'] < ON_TIME_GOAL
        carriers.sort(key=lambda r: (-r['loads'], -r['cost']))

        mode_labels = dict(FREIGHT_MODES)
        modes = self._dash_ranked(current, lambda p: p.freight_mode)
        for row in modes:
            row['mode'] = row.pop('key')
            row['label'] = mode_labels.get(row['mode'], row['mode'])
        modes.sort(key=lambda r: -r['loads'])

        # pickup -> delivery, in days, for loads that recorded their pickup
        transit = [(load.date_done - load.freight_date_picked_up).total_seconds() / 86400
                   for load in current if load.freight_date_picked_up and load.date_done >= load.freight_date_picked_up]

        return {
            'can_see_all': len(self._dash_scopes()) > 1,
            'scope': self._dash_scope(filters['scope']),
            'scopes': self._dash_scopes(),
            'period': period,
            'today': fields.Date.to_string(today),
            'start': fields.Date.to_string(start),
            'prev_start': fields.Date.to_string(prev_start),
            'prev_upto': fields.Date.to_string(prev_upto),
            'goal': ON_TIME_GOAL,
            'totals': self._dash_totals(current),
            'prev': self._dash_totals(prev_elapsed),
            'series': self._dash_series(current, period, start, today),
            'prev_series': self._dash_series(prev_all, period, prev_start, start - timedelta(days=1)),
            'lanes': lanes[:6],
            # lanes that lost money this period (any rank): a problem for the attention panel
            'losing_lanes': [lane for lane in lanes if lane['revenue'] and lane['margin'] < 0][:3],
            'customers': customers[:6],
            'carriers': carriers[:6],
            'modes': modes,
            'pipeline': self._dash_pipeline(extra),
            'transit_days': round(sum(transit) / len(transit), 1) if transit else None,
            'receivables': self._dash_receivables(today, filters),
            'filters': filters,
            'options': self._dash_filter_options(),
            'currency_id': self.env.company.currency_id.id,
            'has_data': bool(self.search_count(base, limit=1)),
        }

    @api.model
    def _dash_receivables(self, today, filters=None):
        Move = self.env['account.move']
        # the receivables card is for those who may read invoices: the Stock Team sees the rest of the dashboard
        invoices = Move.search([
            ('freight_shipment_id', '!=', False), ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('payment_state', 'not in', ('paid', 'in_payment', 'reversed')),
        ] + self._dash_filter_domain(filters, prefix='freight_shipment_id.'), order='invoice_date_due asc, id asc') \
            if Move.has_access('read') else Move
        overdue = invoices.filtered(lambda m: m.invoice_date_due and m.invoice_date_due < today)
        rows = [{
            'id': move.id,
            'name': move.name,
            'customer': move.partner_id.commercial_partner_id.name or '',
            'shipment': move.freight_shipment_id.name,
            'shipment_id': move.freight_shipment_id.id,
            'amount': move.amount_residual_signed,
            'due': fields.Date.to_string(move.invoice_date_due) if move.invoice_date_due else False,
            'days': (today - move.invoice_date_due).days if move.invoice_date_due else 0,
        } for move in invoices[:6]]
        return {
            'total': sum(invoices.mapped('amount_residual_signed')),
            'count': len(invoices),
            'overdue': sum(overdue.mapped('amount_residual_signed')),
            'overdue_count': len(overdue),
            'overdue_ids': overdue.ids,
            'rows': rows,
            'ids': invoices.ids,
        }

    # ------------------------------------------------------------------
    # calendar: pickups, deliveries and due ETAs per day of one month
    # ------------------------------------------------------------------
    @api.model
    def _dash_day_domain(self, day):
        """Loads picked up, delivered or due (ETA of an active load) on local ``day``."""
        lo = fields.Datetime.to_string(self._dash_utc(day))
        hi = fields.Datetime.to_string(self._dash_utc(day + timedelta(days=1)))
        return [('is_freight', '=', True), ('state', '!=', 'cancel'), '|', '|',
                '&', ('scheduled_date', '>=', lo), ('scheduled_date', '<', hi),
                '&', '&', ('freight_stage', '=', 'delivered'), ('date_done', '>=', lo), ('date_done', '<', hi),
                '&', '&', ('freight_stage', 'in', ACTIVE_STAGES), ('freight_eta', '>=', lo), ('freight_eta', '<', hi)]

    @api.model
    def freight_dashboard_calendar(self, month=None, filters=None):
        """Per-day activity of a month (``YYYY-MM``, default: this month)."""
        today = fields.Date.context_today(self)
        first = fields.Date.to_date(f'{month}-01') if month else today.replace(day=1)
        last = first + relativedelta(months=1)
        extra = self._dash_filter_domain(filters)
        lo, hi = self._dash_utc(first), self._dash_utc(last)
        tz = pytz.timezone(self.env.user.tz or 'UTC')

        def local_day(dt):
            """The day of a date in the user's time zone."""
            return pytz.utc.localize(dt).astimezone(tz).date()

        alive = [('is_freight', '=', True), ('state', '!=', 'cancel')] + extra
        loads = self.search(alive + ['|', '|',
            '&', ('scheduled_date', '>=', lo), ('scheduled_date', '<', hi),
            '&', ('date_done', '>=', lo), ('date_done', '<', hi),
            '&', ('freight_eta', '>=', lo), ('freight_eta', '<', hi)])
        now = fields.Datetime.now()
        days = defaultdict(lambda: {'pickups': 0, 'delivered': 0, 'due': 0, 'late': 0, 'revenue': 0.0})
        for load in loads:
            if load.scheduled_date and lo <= load.scheduled_date < hi:
                days[local_day(load.scheduled_date)]['pickups'] += 1
            if load.freight_stage == 'delivered' and load.date_done and lo <= load.date_done < hi:
                day = days[local_day(load.date_done)]
                day['delivered'] += 1
                day['revenue'] += load.freight_price
            if load.freight_eta and lo <= load.freight_eta < hi and load.freight_stage in ACTIVE_STAGES:
                day = days[local_day(load.freight_eta)]
                day['due'] += 1
                day['late'] += int(load.freight_eta < now)
        return {
            'month': first.strftime('%Y-%m'),
            'today': fields.Date.to_string(today),
            'days': {fields.Date.to_string(d): v for d, v in days.items() if first <= d < last},
        }

    @api.model
    def freight_dashboard_day(self, day, filters=None):
        """The loads of one local day for the calendar's agenda: picked up, delivered or due."""
        day = fields.Date.to_date(day)
        lo, hi = self._dash_utc(day), self._dash_utc(day + timedelta(days=1))
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        now = fields.Datetime.now()
        loads = self.search(self._dash_day_domain(day) + self._dash_filter_domain(filters), order='scheduled_date, id')
        stages = dict(self._fields['freight_stage']._description_selection(self.env))

        def hour(dt):
            """The time of a date in the user's time zone."""
            return pytz.utc.localize(dt).astimezone(tz).strftime('%H:%M')

        rows = []
        for load in loads:
            base = {'id': load.id, 'name': load.name, 'route': load.freight_route or '',
                    'customer': load.owner_id.commercial_partner_id.name or '',
                    'carrier': load.freight_carrier_id.name or '', 'stage': stages.get(load.freight_stage, '')}
            if load.scheduled_date and lo <= load.scheduled_date < hi:
                rows.append(dict(base, kind='pickup', time=hour(load.scheduled_date), late=False))
            if load.freight_stage == 'delivered' and load.date_done and lo <= load.date_done < hi:
                rows.append(dict(base, kind='delivered', time=hour(load.date_done), late=False))
            if load.freight_eta and lo <= load.freight_eta < hi and load.freight_stage in ACTIVE_STAGES:
                rows.append(dict(base, kind='due', time=hour(load.freight_eta), late=load.freight_eta < now))
        rows.sort(key=lambda r: (r['time'], r['name']))
        return rows

    def _dash_shipments_action(self, name, domain):
        action = self.env['ir.actions.actions']._for_xml_id('freight_management_system.action_freight_shipments')
        action.update({
            'name': name,
            'domain': domain if domain[:1] == [('is_freight', '=', True)] else [('is_freight', '=', True)] + domain,
            'context': {'freight_shipment': True},
        })
        return action

    @api.model
    def freight_dashboard_open(self, kind, key=None, filters=None):
        """Drill-down from a dashboard row to the standard list views."""
        extra = self._dash_filter_domain(filters)
        if kind == 'day':
            day = fields.Date.to_date(key)
            return self._dash_shipments_action(
                _("Shipments on %s", day.strftime('%d %b %Y')), self._dash_day_domain(day) + extra)
        if kind == 'stage':
            stage = dict(FREIGHT_STAGES).get(key)
            if not stage:
                return False
            return self._dash_shipments_action(
                _("%s shipments", stage), [('state', '!=', 'cancel'), ('freight_stage', '=', key)] + extra)
        if kind == 'late':
            return self._dash_shipments_action(
                _("Late shipments"), [('state', '!=', 'cancel'), ('freight_is_late', '=', True)] + extra)
        if kind == 'invoices':
            return {
                'type': 'ir.actions.act_window',
                'name': _("Unpaid freight invoices"),
                'res_model': 'account.move',
                'views': [[False, 'list'], [False, 'form']],
                'domain': [('id', 'in', key or [])],
            }
        if kind == 'invoice':
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': int(key),
                'views': [[False, 'form']],
            }
        return False
