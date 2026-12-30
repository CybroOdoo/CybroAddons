# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
import logging
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Statuses of a QC test order that still wait for a decision.
QC_OPEN_STATUSES = ['draft', 'in_progress', 'under_investigation']


class PharmaDashboard(models.AbstractModel):
    """Data of the pharma overview dashboard.

    The client asks for one payload with :meth:`get_data`. Every pharma
    module adds its own figures by inheriting this model and defining a
    ``_pd_collect_<name>`` method, so the client never has to guess which
    models or fields exist.

    Two kinds of figures are kept apart on purpose:

    * "now" figures (backlogs, holds, overdue items) describe the current
      position and ignore the selected period;
    * "period" figures (throughput, trends) only count what falls inside the
      selected period.
    """
    _name = 'pharma.dashboard'
    _description = 'Pharma Overview Dashboard'

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @api.model
    def get_data(self, filters=None):
        """Return the whole dashboard payload for the given period."""
        p = self._pd_params(filters or {})
        data = {
            'generated_at': fields.Datetime.to_string(p['now']),
            'date_from': fields.Date.to_string(p['date_from']),
            'date_to': fields.Date.to_string(p['date_to']),
            'attention': [],
            'now': [],
            'due': [],
            'widgets': {key: [] for key, _label in self._pd_tabs()},
            'errors': [],
        }
        collectors = sorted(
            name for name in dir(type(self)) if name.startswith('_pd_collect_'))
        for name in collectors:
            try:
                with self.env.cr.savepoint():
                    getattr(self, name)(data, p)
            except Exception:  # pylint: disable=broad-except
                # A broken section must never show up as "0": report it.
                _logger.exception('Pharma dashboard: %s failed', name)
                data['errors'].append(
                    name[len('_pd_collect_'):].replace('_', ' ').title())

        level_rank = {'danger': 0, 'warn': 1}
        data['attention'].sort(
            key=lambda row: (level_rank.get(row['level'], 2), -row['rank']))
        data['attention_total'] = len(data['attention'])
        data['attention_critical'] = len(
            [row for row in data['attention'] if row['level'] == 'danger'])
        data['attention'] = data['attention'][:40]
        data['now'].sort(key=lambda tile: tile['sequence'])
        data['due'].sort(key=lambda row: row['date'])
        data['due'] = data['due'][:25]
        tabs = []
        for key, label in self._pd_tabs():
            widgets = sorted(data['widgets'][key], key=lambda w: w['sequence'])
            # A figures card flagged "top" is shown in the priority area
            # while the exception queue is collapsed.
            for widget in widgets:
                widget['top'] = bool(
                    widget.get('top') and widget['type'] == 'stats')
            if widgets:
                tabs.append({'key': key, 'label': label, 'widgets': widgets})
        data['tabs'] = tabs
        del data['widgets']
        return data

    # ------------------------------------------------------------------
    # Helpers shared by the collectors
    # ------------------------------------------------------------------
    @api.model
    def _pd_tabs(self):
        """Sections of the dashboard page, in display order.

        Ordered by GMP/GDP priority: product quality first, then product
        integrity in storage, batch disposition, the GMP systems behind
        them, and the supply chain last.
        """
        return [
            ('quality', self.env._('Quality')),
            ('cold_chain', self.env._('Cold Chain')),
            ('production', self.env._('Production & Release')),
            ('compliance', self.env._('Compliance')),
            ('dispatch', self.env._('Supply Chain')),
        ]

    @api.model
    def _pd_params(self, filters):
        """Turn the client filters into the dates every collector needs."""
        tz = pytz.timezone(self.env.user.tz or 'UTC')
        now = fields.Datetime.now()
        today = pytz.utc.localize(now).astimezone(tz).date()
        date_to = fields.Date.to_date(filters.get('date_to')) or today
        date_from = fields.Date.to_date(filters.get('date_from')) \
            or date_to - timedelta(days=29)
        if date_from > date_to:
            date_from = date_to

        def to_utc(day, at):
            local = tz.localize(datetime.combine(day, at))
            return local.astimezone(pytz.utc).replace(tzinfo=None)

        days = (date_to - date_from).days + 1
        return {
            'now': now,
            'today': today,
            'in7': today + timedelta(days=7),
            'in30': today + timedelta(days=30),
            'date_from': date_from,
            'date_to': date_to,
            'dt_from': to_utc(date_from, time.min),
            'dt_to': to_utc(date_to, time.max),
            'granularity': 'day' if days <= 31 else 'week' if days <= 180 else 'month',
        }

    @api.model
    def _pd_can(self, *model_names):
        """True when every model exists and the user may read it."""
        return all(
            name in self.env and self.env[name].has_access('read')
            for name in model_names)

    @api.model
    def _pd_period(self, p, field='create_date', date=False):
        """Domain keeping the records of the selected period."""
        if date:
            return [(field, '>=', p['date_from']), (field, '<=', p['date_to'])]
        return [(field, '>=', p['dt_from']), (field, '<=', p['dt_to'])]

    @api.model
    def _pd_action(self, name, model, domain=None, res_id=None, xmlid=None):
        """Window action for a drill-down.

        With ``xmlid`` the views and the search view of the module's own
        action are reused, so the user lands on the usual screens.
        """
        action = {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': model,
            'target': 'current',
            'context': {},
        }
        views = []
        ref = xmlid and self.env.ref(xmlid, raise_if_not_found=False)
        if ref and ref._name == 'ir.actions.act_window':
            ref = ref.sudo()
            views = [[view_id, mode] for view_id, mode in ref.views]
            if ref.search_view_id:
                action['search_view_id'] = [ref.search_view_id.id, 'search']
        if res_id:
            form = next((v for v in views if v[1] == 'form'), [False, 'form'])
            action.update(res_id=res_id, views=[form])
            return action
        if not views:
            views = [[False, 'list'], [False, 'form']]
        if not any(mode == 'form' for _view_id, mode in views):
            views.append([False, 'form'])
        action.update(domain=domain or [], views=views)
        return action

    @api.model
    def _pd_span(self, p, value):
        """Short age of a date or datetime: ('3d', seconds)."""
        if not value:
            return '', 0
        if isinstance(value, datetime):
            seconds = (p['now'] - value).total_seconds()
        else:
            seconds = (p['today'] - value).days * 86400
        seconds = max(seconds, 0)
        if seconds < 3600:
            text = '%dm' % (seconds // 60)
        elif seconds < 86400:
            text = '%dh' % (seconds // 3600)
        else:
            text = '%dd' % (seconds // 86400)
        return text, seconds

    @api.model
    def _pd_attention(self, data, p, tag, level, title, action,
                      since=None, kind='open', action_label=None):
        """Add one row to the "Needs attention" queue.

        :param level: 'danger' or 'warn'
        :param since: date or datetime the item has been waiting from
        :param kind: 'open', 'overdue' or 'ago'; words the age
        """
        text, seconds = self._pd_span(p, since)
        age = ''
        if text:
            age = {
                'overdue': self.env._('%s overdue', text),
                'ago': self.env._('%s ago', text),
            }.get(kind, self.env._('%s open', text))
        data['attention'].append({
            'tag': tag,
            'level': level,
            'title': title,
            'age': age,
            'rank': seconds,
            'action_label': action_label or self.env._('Open'),
            'action': action,
        })

    @api.model
    def _pd_now(self, data, sequence, label, value, action, level='danger', hint=''):
        """Add a tile to the "Now" strip; a zero tile is always calm."""
        data['now'].append({
            'sequence': sequence,
            'label': label,
            'value': value,
            'level': level if value else 'ok',
            'hint': hint,
            'action': action,
        })

    @api.model
    def _pd_due(self, data, p, title, date, action, kind=''):
        """Add a row to the "Due in the next 7 days" list."""
        if isinstance(date, datetime):
            date = date.date()
        days = (date - p['today']).days
        if days <= 0:
            when = self.env._('Today')
        elif days == 1:
            when = self.env._('Tomorrow')
        else:
            when = date.strftime('%a %d')
        data['due'].append({
            'title': title,
            'kind': kind,
            'date': fields.Date.to_string(date),
            'when': when,
            'level': 'warn' if days <= 1 else 'ok',
            'action': action,
        })

    @api.model
    def _pd_stat(self, label, value, action=None, level=None, sub=''):
        """One figure of a 'stats' widget; the level only shows when > 0."""
        return {
            'label': label,
            'value': value,
            'level': level if value else None,
            'sub': sub,
            'action': action,
        }

    @api.model
    def _pd_widget(self, data, tab, sequence, widget_type, title, scope='now',
                   size='half', **values):
        """Add a widget to a tab.

        :param scope: 'now' (current position) or 'period' (selected period);
            shown next to the title so the two are never confused.
        :param size: preferred width on the twelve-column grid: 'quarter',
            'third', 'half', 'wide' (two thirds) or 'full'. The client
            stretches the cards of a row so that the row is always filled

        A 'stats' widget given ``top=True`` is shown in the priority area
        at the top of the page instead of in its row, for as long as the
        exception queue is collapsed.
        """
        widget = {
            'key': '%s_%s' % (tab, sequence),
            'sequence': sequence,
            'type': widget_type,
            'title': title,
            'scope': scope,
            'size': size,
        }
        widget.update(values)
        data['widgets'][tab].append(widget)
        return widget

    @api.model
    def _pd_time_series(self, p, specs):
        """Counts per day, week or month of the selected period.

        :param specs: list of (label, color, model, domain, date_field)
        :return: (labels, datasets) ready for a 'chart' widget
        """
        granularity = p['granularity']
        series = []
        keys = set()
        for label, color, model, domain, field in specs:
            groups = self.env[model]._read_group(
                domain + self._pd_period(p, field),
                ['%s:%s' % (field, granularity)], ['__count'])
            counts = {}
            for start, count in groups:
                if not start:
                    continue
                key = start.date() if isinstance(start, datetime) else start
                counts[key] = counts.get(key, 0) + count
            keys.update(counts)
            series.append((label, color, counts))
        ordered = sorted(keys)
        fmt = '%b %Y' if granularity == 'month' else '%d %b'
        labels = [key.strftime(fmt) for key in ordered]
        datasets = [{
            'label': label,
            'color': color,
            'data': [counts.get(key, 0) for key in ordered],
        } for label, color, counts in series]
        return labels, datasets

    # ------------------------------------------------------------------
    # Core figures: lots, QC, OOS, production
    # ------------------------------------------------------------------
    @api.model
    def _pd_collect_base(self, data, p):
        if self._pd_can('stock.lot'):
            self._pd_base_lots(data, p)
        if self._pd_can('pharma.qc.test.order'):
            self._pd_base_qc(data, p)
        if self._pd_can('pharma.oos.investigation'):
            self._pd_base_oos(data, p)

    @api.model
    def _pd_lot_action(self, name, domain=None, res_id=None):
        return self._pd_action(
            name, 'stock.lot', domain, res_id=res_id,
            xmlid='stock.action_production_lot_form')

    @api.model
    def _pd_base_lots(self, data, p):
        Lot = self.env['stock.lot']
        counts = dict(Lot._read_group(
            [('lot_status', '!=', False)], ['lot_status'], ['__count']))

        # No "Lots On Hold" Now tile: the count is the "On hold" slice of the
        # "Lot status" chart, and each held lot is in the attention queue.
        held = Lot.search(
            [('lot_status', '=', 'on_hold')],
            order='status_changed_on asc, id asc', limit=5)
        for lot in held:
            self._pd_attention(
                data, p, self.env._('ON HOLD'), 'warn',
                self.env._('%(lot)s — %(product)s is on hold',
                  lot=lot.name, product=lot.product_id.display_name),
                self._pd_lot_action(lot.name, res_id=lot.id),
                since=lot.status_changed_on or lot.create_date,
                action_label=self.env._('Review'))

        statuses = [
            ('quarantine', self.env._('Quarantine'), 'gold'),
            ('approved', self.env._('Approved'), 'aqua'),
            ('released', self.env._('Released (FG)'), 'primary'),
            ('on_hold', self.env._('On hold'), 'gold_light'),
            ('rejected', self.env._('Rejected'), 'muted'),
            ('recalled', self.env._('Recalled'), 'danger'),
        ]
        self._pd_widget(
            data, 'production', 20, 'chart', self.env._('Lot status'), chart_type='doughnut',
            labels=[label for _key, label, _color in statuses],
            datasets=[{
                'label': self.env._('Lots'),
                'colors': [color for _key, _label, color in statuses],
                'data': [counts.get(key, 0) for key, _label, _color in statuses],
            }],
            actions=[
                self._pd_lot_action(self.env._('Lots — %s', label), [('lot_status', '=', key)])
                for key, label, _color in statuses],
            empty=self.env._('No lots yet'))

        # Expiry only matters for lots that are still physically in stock.
        in_stock = [
            ('lot_status', 'not in', ['rejected', 'recalled']),
            ('quant_ids', 'any', [
                ('quantity', '>', 0), ('location_id.usage', '=', 'internal')]),
        ]
        now = p['now']
        buckets = [
            (self.env._('Expired'), [('expiration_date', '<', now)], 'danger'),
            (self.env._('Within 30 days'), [
                ('expiration_date', '>=', now),
                ('expiration_date', '<', now + timedelta(days=30))], 'gold'),
            (self.env._('31–60 days'), [
                ('expiration_date', '>=', now + timedelta(days=30)),
                ('expiration_date', '<', now + timedelta(days=60))], 'aqua'),
            (self.env._('61–90 days'), [
                ('expiration_date', '>=', now + timedelta(days=60)),
                ('expiration_date', '<', now + timedelta(days=90))], 'primary'),
        ]
        self._pd_widget(
            data, 'production', 40, 'chart', self.env._('Expiry of stock on hand'),
            chart_type='bar', horizontal=True,
            hint=self.env._('Lots in stock, rejected and recalled lots excluded'),
            labels=[label for label, _domain, _color in buckets],
            datasets=[{
                'label': self.env._('Lots'),
                'colors': [color for _label, _domain, color in buckets],
                'data': [
                    Lot.search_count(in_stock + domain)
                    for _label, domain, _color in buckets],
            }],
            actions=[
                self._pd_lot_action(self.env._('Stock on hand — %s', label), in_stock + domain)
                for label, domain, _color in buckets],
            empty=self.env._('No stock expiring within 90 days'))

        expiring = Lot.search(in_stock + [
            ('expiration_date', '>=', now),
            ('expiration_date', '<', now + timedelta(days=7)),
        ], order='expiration_date asc', limit=8)
        for lot in expiring:
            self._pd_due(
                data, p,
                self.env._('%(lot)s — %(product)s expires',
                  lot=lot.name, product=lot.product_id.display_name),
                lot.expiration_date,
                self._pd_lot_action(lot.name, res_id=lot.id), kind=self.env._('Expiry'))
        retests = Lot.search([
            ('retest_date', '>=', p['today']), ('retest_date', '<=', p['in7']),
            ('lot_status', 'in', ['quarantine', 'approved', 'released']),
        ], order='retest_date asc', limit=8)
        for lot in retests:
            self._pd_due(
                data, p,
                self.env._('%(lot)s — %(product)s retest',
                  lot=lot.name, product=lot.product_id.display_name),
                lot.retest_date,
                self._pd_lot_action(lot.name, res_id=lot.id), kind=self.env._('Retest'))

    @api.model
    def _pd_base_qc(self, data, p):
        Test = self.env['pharma.qc.test.order']
        xmlid = 'pharmaceutical_base.pharma_qc_test_order'
        stages = [
            ('incoming', self.env._('Incoming')),
            ('ipqc', self.env._('In-process')),
            ('finished', self.env._('Finished product')),
        ]
        open_domain = [('status', 'in', QC_OPEN_STATUSES)]
        open_by_stage = dict(Test._read_group(open_domain, ['stage'], ['__count']))
        items = [
            self._pd_stat(
                self.env._('%s tests pending', label), open_by_stage.get(stage, 0),
                action=self._pd_action(
                    self.env._('%s tests pending', label), 'pharma.qc.test.order',
                    open_domain + [('stage', '=', stage)], xmlid=xmlid))
            for stage, label in stages
        ]
        investigating = [('status', '=', 'under_investigation')]
        items.append(self._pd_stat(
            self.env._('Tests under investigation'), Test.search_count(investigating),
            level='warn',
            action=self._pd_action(
                self.env._('Tests under investigation'), 'pharma.qc.test.order',
                investigating, xmlid=xmlid)))
        self._pd_widget(
            data, 'quality', 10, 'stats', self.env._('QC testing backlog'),
            size='third', items=items)

        period = self._pd_period(p)
        by_stage_status = {
            (stage, status): count
            for stage, status, count in Test._read_group(
                period, ['stage', 'status'], ['__count'])
        }

        def total(statuses):
            return sum(
                count for (_stage, status), count in by_stage_status.items()
                if status in statuses)

        passed, failed = total(['passed']), total(['failed'])
        decided = passed + failed
        # Passed / failed / open counts are in the stacked chart below, so
        # this widget only keeps the figures the chart cannot show.
        period_items = [
            self._pd_stat(
                self.env._('Pass rate'),
                '%d%%' % round(passed * 100 / decided) if decided else '—',
                sub=self.env._('%(failed)s failed of %(decided)s decided',
                      failed=failed, decided=decided),
                action=self._pd_action(
                    self.env._('QC tests decided in period'), 'pharma.qc.test.order',
                    period + [('status', 'in', ['passed', 'failed'])], xmlid=xmlid)),
        ]
        if self._pd_can('pharma.ipqc.result'):
            ipqc_fail = period + [('result', '=', 'fail')]
            period_items.append(self._pd_stat(
                self.env._('In-process control failures'),
                self.env['pharma.ipqc.result'].search_count(ipqc_fail),
                level='warn',
                action=self._pd_action(
                    self.env._('In-process control failures'), 'pharma.ipqc.result',
                    ipqc_fail, xmlid='pharmaceutical_base.pharma_ipqc_result_action')))
        if self._pd_can('pharma.oos.investigation'):
            Oos = self.env['pharma.oos.investigation']
            oos_xmlid = 'pharmaceutical_base.pharma_oos_investigation_action'
            raised = period
            closed = self._pd_period(p, 'closed_on')
            period_items += [
                self._pd_stat(
                    self.env._('OOS raised'), Oos.search_count(raised), level='warn',
                    action=self._pd_action(
                        self.env._('OOS raised in period'), 'pharma.oos.investigation',
                        raised, xmlid=oos_xmlid)),
                self._pd_stat(
                    self.env._('OOS closed'), Oos.search_count(closed),
                    action=self._pd_action(
                        self.env._('OOS closed in period'), 'pharma.oos.investigation',
                        closed, xmlid=oos_xmlid)),
            ]
        self._pd_widget(
            data, 'quality', 70, 'stats', self.env._('QC and OOS results'), scope='period',
            size='third', items=period_items)

        self._pd_widget(
            data, 'quality', 15, 'chart', self.env._('QC outcome by stage'), scope='period',
            size='third', chart_type='bar', stacked=True,
            labels=[label for _stage, label in stages],
            datasets=[{
                'label': label, 'color': color,
                'data': [
                    sum(by_stage_status.get((stage, status), 0) for status in statuses)
                    for stage, _label in stages],
            } for label, color, statuses in [
                (self.env._('Passed'), 'primary', ['passed']),
                (self.env._('Failed'), 'danger', ['failed']),
                (self.env._('Still open'), 'gold', QC_OPEN_STATUSES),
            ]],
            actions=[
                self._pd_action(
                    self.env._('%s QC tests', label), 'pharma.qc.test.order',
                    period + [('stage', '=', stage)], xmlid=xmlid)
                for stage, label in stages],
            empty=self.env._('No QC tests in this period'))

    @api.model
    def _pd_base_oos(self, data, p):
        Oos = self.env['pharma.oos.investigation']
        xmlid = 'pharmaceutical_base.pharma_oos_investigation_action'
        open_domain = [('closed_on', '=', False)]
        by_phase = dict(Oos._read_group(open_domain, ['phase'], ['__count']))
        open_count = sum(by_phase.values())
        self._pd_now(
            data, 20, self.env._('Open OOS'), open_count,
            self._pd_action(
                self.env._('Open OOS Investigations'), 'pharma.oos.investigation',
                open_domain, xmlid=xmlid),
            hint=self.env._('Phase I: %(p1)s · Phase II: %(p2)s',
                   p1=by_phase.get('phase_1', 0), p2=by_phase.get('phase_2', 0)))
        for oos in Oos.search(open_domain, order='create_date asc', limit=5):
            phase_two = oos.phase == 'phase_2'
            self._pd_attention(
                data, p, self.env._('OOS'), 'danger' if phase_two else 'warn',
                self.env._('%(name)s — %(product)s (%(lot)s), %(phase)s',
                  name=oos.display_name,
                  product=oos.product_id.display_name or self.env._('no product'),
                  lot=oos.lot_id.name or self.env._('no lot'),
                  phase=self.env._('Phase II') if phase_two else self.env._('Phase I')),
                self._pd_action(
                    oos.display_name, 'pharma.oos.investigation',
                    res_id=oos.id, xmlid=xmlid),
                since=oos.create_date, action_label=self.env._('Investigate'))
