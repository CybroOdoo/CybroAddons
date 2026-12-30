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
from odoo import api, models

from .res_partner import CREW_ROLES

# Shipments that have left the warehouse and are not delivered yet.
ON_THE_ROAD = ['dispatched', 'in_transit']


class PharmaDashboard(models.AbstractModel):
    """Shipment and transporter figures of the pharma overview dashboard."""
    _inherit = 'pharma.dashboard'

    @api.model
    def _pd_collect_dispatch(self, data, p):
        if self._pd_can('pharma.shipment'):
            self._pd_shipments(data, p)
        if self._pd_can('pharma.transport.contract'):
            self._pd_transport_contracts(data, p)
        if self._pd_can('res.partner'):
            self._pd_transporters(data, p)

    @api.model
    def _pd_shipments(self, data, p):
        _ = self.env._
        Shipment = self.env['pharma.shipment']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.shipment', domain, res_id=res_id,
                xmlid='pharma_dispatch.pharma_shipment_action')

        by_state = dict(Shipment._read_group(
            [('state', 'in', ['draft', 'ready', 'on_hold'] + ON_THE_ROAD)],
            ['state'], ['__count']))
        on_hold = [('state', '=', 'on_hold')]
        late = [
            ('state', 'in', ON_THE_ROAD),
            ('expected_delivery_date', '<', p['now'])]
        late_count = Shipment.search_count(late)

        for shipment in Shipment.search(on_hold, order='dispatch_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('ON HOLD'), 'danger',
                self.env._('%(name)s — shipment to %(partner)s on hold for a QA decision',
                  name=shipment.display_name,
                  partner=shipment.partner_id.display_name or self.env._('several customers')),
                action(shipment.display_name, res_id=shipment.id),
                since=shipment.dispatch_date or shipment.create_date,
                action_label=self.env._('Inspect'))
        for shipment in Shipment.search(
                late, order='expected_delivery_date asc', limit=5):
            self._pd_attention(
                data, p, self.env._('LATE'), 'warn',
                self.env._('%(name)s — delivery to %(partner)s is late',
                  name=shipment.display_name,
                  partner=shipment.partner_id.display_name or self.env._('several customers')),
                action(shipment.display_name, res_id=shipment.id),
                since=shipment.expected_delivery_date, kind='overdue',
                action_label=self.env._('Track'))

        stages = [
            ('draft', self.env._('Draft'), None),
            ('ready', self.env._('Ready'), None),
            ('dispatched', self.env._('Dispatched'), None),
            ('in_transit', self.env._('In transit'), None),
            ('on_hold', self.env._('On hold'), 'danger'),
        ]
        self._pd_widget(
            data, 'dispatch', 10, 'pipeline', self.env._('Shipments'), size='wide',
            hint=self.env._('%s late in transit', late_count),
            stages=[{
                'label': label,
                'value': by_state.get(state, 0),
                'level': level if by_state.get(state) else None,
                'action': action(
                    self.env._('Shipments — %s', label), [('state', '=', state)]),
            } for state, label, level in stages])

    @api.model
    def _pd_transport_contracts(self, data, p):
        _ = self.env._
        Contract = self.env['pharma.transport.contract']

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'pharma.transport.contract', domain, res_id=res_id,
                xmlid='pharma_dispatch.pharma_transport_contract_action')

        active = [('state', '=', 'active')]
        lapsed = active + [('date_end', '<', p['today'])]
        lapsed_count = Contract.search_count(lapsed)
        if lapsed_count:
            oldest = Contract.search(lapsed, order='date_end asc', limit=1)
            self._pd_attention(
                data, p, self.env._('EXPIRED'), 'warn',
                self.env._('%s active transport contract(s) past their end date',
                  lapsed_count),
                action(self.env._('Transport contracts past their end date'), lapsed),
                since=oldest.date_end, kind='overdue', action_label=self.env._('Renew'))
        soon = active + [
            ('date_end', '>=', p['today']), ('date_end', '<=', p['in7'])]
        for contract in Contract.search(soon, order='date_end asc', limit=8):
            self._pd_due(
                data, p, self.env._('%s — transport contract ends', contract.display_name),
                contract.date_end,
                action(contract.display_name, res_id=contract.id),
                kind=self.env._('Contract'))

    @api.model
    def _pd_transporters(self, data, p):
        """Transporters with the drivers and escorts who crew their vehicles."""
        _ = self.env._
        Partner = self.env['res.partner']
        xmlid = 'base.action_partner_form'

        def action(name, domain=None, res_id=None):
            return self._pd_action(
                name, 'res.partner', domain, res_id=res_id, xmlid=xmlid)

        transporters_domain = [('transport_role', '=', 'transporter')]
        crew_domain = [('transport_role', 'in', list(CREW_ROLES))]
        transporters = Partner.search(transporters_domain, order='name')
        crew = Partner.search(
            crew_domain + [('commercial_partner_id', 'in', transporters.ids)])
        # The qualification is computed (licence and background check dates),
        # so it is read on the records rather than searched.
        not_qualified = crew.filtered(
            lambda person: person.transport_qualification_state == 'not_qualified')
        expiring = crew.filtered(
            lambda person: person.transport_qualification_state == 'expiring')

        crew_by_transporter = {}
        for person in crew:
            crew_by_transporter.setdefault(
                person.commercial_partner_id.id, Partner)
            crew_by_transporter[person.commercial_partner_id.id] |= person

        rows = []
        for transporter in transporters:
            people = crew_by_transporter.get(transporter.id, Partner)
            drivers = people.filtered(lambda person: person.transport_role == 'driver')
            escorts = people - drivers
            qualified = people.filtered(
                lambda person: person.transport_qualification_state == 'qualified')
            if not people:
                level, badge = 'danger', self.env._('No crew')
            elif people & not_qualified:
                level = 'danger'
                badge = self.env._('%(ok)s / %(total)s qualified',
                          ok=len(qualified), total=len(people))
            elif people & expiring:
                level = 'warn'
                badge = self.env._('%s expiring', len(people & expiring))
            else:
                level = 'ok'
                badge = self.env._('%s qualified', len(people))
            names = ', '.join(people[:4].mapped('name'))
            if len(people) > 4:
                names += self.env._(' and %s more', len(people) - 4)
            rows.append({
                'title': transporter.display_name,
                'sub': self.env._('%(drivers)s driver(s), %(escorts)s escort(s)%(names)s',
                         drivers=len(drivers), escorts=len(escorts),
                         names=names and ' · %s' % names or ''),
                'badge': badge,
                'level': level,
                # Opens the crew; without crew, the transporter itself.
                'action': action(
                    self.env._('Crew of %s', transporter.display_name),
                    crew_domain + [('commercial_partner_id', '=', transporter.id)])
                if people else action(transporter.display_name, res_id=transporter.id),
                'rank': (0 if level == 'danger' else 1 if level == 'warn' else 2),
            })
        rows.sort(key=lambda row: row.pop('rank'))

        self._pd_widget(
            data, 'dispatch', 20, 'list', self.env._('Transporters with drivers'), size='wide',
            hint=self.env._('Drivers and escorts by transporter, unqualified crew first'),
            items=[
                self._pd_stat(
                    self.env._('Transporters'), len(transporters),
                    action=action(self.env._('Transporters'), transporters_domain)),
                self._pd_stat(
                    self.env._('Drivers and escorts'), len(crew),
                    action=action(
                        self.env._('Drivers and escorts'),
                        crew_domain + [('commercial_partner_id', 'in', transporters.ids)])),
                self._pd_stat(
                    self.env._('Not qualified'), len(not_qualified), level='danger',
                    action=action(
                        self.env._('Crew not qualified'), [('id', 'in', not_qualified.ids)])),
            ],
            rows=rows[:5], empty=self.env._('No transporter registered'))
