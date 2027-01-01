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

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDriverSamples(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.samples = cls.env['wm.sample.data'].with_user(cls.env.ref('base.user_admin'))

    def _started_an_hour_ago(self, route):
        # Everything in a test shares one transaction time: without this, the next
        # vehicle inspection would seem older than this route
        route.actual_start -= timedelta(hours=1)

    def test_driver_day_can_be_repeated(self):
        Route = self.env['wm.route']
        first = Route.browse(self.samples.action_prepare_driver_day()['res_id'])
        orders = first.collection_order_ids
        self.assertEqual(first.state, 'running')
        self.assertEqual(len(orders), 8)
        self.assertEqual(set(orders.mapped('state')), {'dispatched'})
        self.assertEqual(orders.driver_id, self.env.ref('wm_base.partner_driver'))

        again = Route.browse(self.samples.action_prepare_driver_day()['res_id'])
        self.assertEqual(again, first, 'An untouched day is reused')

        self._started_an_hour_ago(first)
        started = orders.sorted('scheduled_start')[0]
        self.env['wm.collection.order.status.log'].log_stop_event(
            started, 'en_route', driver=self.env.ref('wm_collection.user_driver'))
        second = Route.browse(self.samples.action_prepare_driver_day()['res_id'])
        self.assertNotEqual(second, first)
        self.assertEqual(set(orders.mapped('state')), {'cancelled'})
        self.assertEqual(len(second.collection_order_ids), 8)

    def test_driver_day_closes_the_route(self):
        route = self.env['wm.route'].browse(self.samples.action_prepare_driver_day()['res_id'])
        for order in route.collection_order_ids:
            for line in order.order_line_ids:
                line.weight = line.estimated_weight
            order.action_start()
            order.action_complete()
        self.assertEqual(route.state, 'completed')
        batches = self.env['waste.batch'].search([('route_id', '=', route.id)])
        self.assertEqual(len(batches), 4, 'One batch per waste category')
        self.assertEqual(sum(batches.mapped('intake_weight')), 3210)
        self._started_an_hour_ago(route)
        # And the day can be prepared again afterwards
        again = self.env['wm.route'].browse(self.samples.action_prepare_driver_day()['res_id'])
        self.assertEqual(again.state, 'running')

    def test_driver_cannot_prepare(self):
        with self.assertRaises(AccessError):
            self.samples.with_user(self.env.ref('wm_collection.user_driver')).action_prepare_driver_day()
