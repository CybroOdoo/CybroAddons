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

from datetime import timedelta

from odoo import Command, api, models
from odoo.exceptions import AccessError

# (collection point, hour, minute, [(product, estimated kg)])
DRIVER_STOPS = [
    ('camp', 7, 0, [('wm_collection.product_ordinary', 320), ('wm_collection.product_plastic_bottles', 45)]),
    ('cantine', 7, 45, [('wm_collection.product_ordinary', 410), ('wm_collection.product_plastic_bottles', 60)]),
    ('infirmerie', 8, 30, [('wm_collection.product_ordinary', 35)]),
    ('atelier', 9, 15, [('wm_collection.product_used_oil', 880), ('wm_collection.product_oil_filters', 95)]),
    ('centrale', 10, 45, [('wm_collection.product_used_oil', 704), ('wm_collection.product_oil_filters', 60)]),
    ('usine', 12, 0, [('wm_collection.product_soiled_drums', 140), ('wm_collection.product_plastic_bottles', 80)]),
    ('carburant', 14, 0, [('wm_collection.product_used_oil', 176), ('wm_collection.product_oil_filters', 25)]),
    ('piste', 15, 30, [('wm_collection.product_ordinary', 150), ('wm_collection.product_plastic_bottles', 30)]),
]


class WmSampleData(models.AbstractModel):
    """The driver's day at a remote mining site."""
    _inherit = 'wm.sample.data'

    @api.model
    def _load_driver_samples(self):
        if self._run_once('driver'):
            self._as_manager().action_prepare_driver_day()

    @api.model
    def action_prepare_driver_day(self):
        """Send the eight mining site stops for today to the driver.

        An untouched route of today is reused. Otherwise unfinished stops of
        earlier runs are cancelled first, so the day can be rehearsed again.
        """
        if not (self.env.user.has_group('wm_base.group_wm_dispatcher')
                or self.env.user.has_group('wm_base.group_wm_ops_manager') or self.env.is_admin()):
            raise AccessError(self.env._("Only dispatchers and operations managers can prepare the driver's day."))
        today = self._today()
        driver = self._ref('wm_base.partner_driver')
        vehicle = self._ref('wm_collection.vehicle_truck')
        points = {name: self._ref(f'wm_driver_app.point_faleme_{name}') for name, *_rest in DRIVER_STOPS}
        point_ids = [point.id for point in points.values()]
        Order = self.env['wm.collection.order']

        route = self.env['wm.route'].search([
            ('date', '=', today), ('driver_id', '=', driver.id), ('state', '=', 'running'),
            ('line_ids.collection_point_id', 'in', point_ids),
        ], order='id desc', limit=1)
        orders = route.collection_order_ids
        if len(orders) == len(points) and all(
                order.state == 'dispatched' and not order.status_log_ids for order in orders):
            return self._open_route(route)

        unfinished = Order.search([
            ('collection_point_id', 'in', point_ids), ('driver_id', '=', driver.id),
            ('state', 'in', ('draft', 'dispatched', 'in_progress', 'missed')),
        ])
        for order in unfinished:
            order.action_cancel()

        route = self.env['wm.route'].create({
            'date': today,
            'zone_id': self._ref('wm_driver_app.zone_kedougou').id,
            'vehicle_id': vehicle.id,
            'driver_id': driver.id,
            'line_ids': [Command.create({'collection_point_id': points[name].id, 'sequence': index * 10})
                         for index, (name, *_rest) in enumerate(DRIVER_STOPS, start=1)],
        })
        Order.create([{
            'partner_id': points[name].partner_id.id,
            'collection_point_id': points[name].id,
            'vehicle_id': vehicle.id,
            'driver_id': driver.id,
            'scheduled_start': self._at(today, hour, minute),
            'scheduled_end': self._at(today, hour, minute) + timedelta(minutes=30),
            'estimated_weight': sum(weight for _product, weight in lines),
            'order_line_ids': [Command.create({
                'category_id': self._ref(product).wm_waste_category_id.id,
                'product_id': self._ref(product).id,
                'estimated_weight': weight,
            }) for product, weight in lines],
        } for name, hour, minute, lines in DRIVER_STOPS])
        self._check_vehicle()
        route.action_dispatch_route()
        # A started route closes, and creates its waste batches, after its last stop
        route.action_start_route()
        return self._open_route(route)

    def _open_route(self, route):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'wm.route',
            'res_id': route.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
        }
