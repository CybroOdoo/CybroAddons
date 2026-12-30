##############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Jigin K (Contact : odoo@cybrosys.com)
#
#    This program is under the terms of the Odoo Proprietary License v1.0
#    (OPL-1)
#    It is forbidden to publish, distribute, sublicense, or sell copies of the
#    Software or modified copies of the Software.
#
#    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
#    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
#    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
#    IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM
#    DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
#    OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE
#    USE OR OTHER DEALINGS IN THE SOFTWARE.
#
##############################################################################
from odoo import Command
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon
from odoo.addons.pos_restaurant.tests.test_frontend import TestFrontendCommon


@tagged('post_install', '-at_install')
class TestPosOrderTypeUi(TestPointOfSaleHttpCommon):
    """Check the Order Type control button works in the POS frontend."""

    def test_order_type_button_sets_order_type(self):
        """The Order Type button must appear and assign the chosen type."""
        delivery = self.env['pos.order.type'].create({'name': 'Delivery'})
        self.main_pos_config.write({
            'is_order_type': True,
            'order_type_ids': [Command.set(delivery.ids)],
        })
        self.main_pos_config.with_user(self.pos_user).open_ui()

        self.start_pos_tour('pos_order_types_select_order_type')

        order = self.env['pos.order'].search(
            [('config_id', '=', self.main_pos_config.id)],
            order='id desc', limit=1,
        )
        self.assertEqual(
            order.order_type_id, delivery,
            "The order type picked in the POS must be stored on the order.",
        )

    def test_order_type_appears_on_receipt(self):
        """The order type must be rendered on the server-side POS receipt."""
        delivery = self.env['pos.order.type'].create({'name': 'Parcel Delivery'})
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        order = self.env['pos.order'].create({
            'company_id': self.main_pos_config.company_id.id,
            'session_id': session.id,
            'amount_total': 0,
            'amount_paid': 0,
            'amount_tax': 0,
            'amount_return': 0,
            'order_type_id': delivery.id,
        })

        data = order.order_receipt_generate_data()
        self.assertEqual(
            data['extra_data'].get('order_type_name'), 'Parcel Delivery',
            "The receipt payload must carry the order type name.",
        )

        html = order.order_receipt_generate_html()
        html = html.decode() if isinstance(html, bytes) else str(html)
        self.assertIn(
            'Parcel Delivery', html,
            "The rendered receipt must display the order type.",
        )

    def test_receipt_omits_order_type_when_unset(self):
        """No order type must mean no stray 'Order Type' block on the receipt."""
        self.main_pos_config.with_user(self.pos_user).open_ui()
        session = self.main_pos_config.current_session_id
        order = self.env['pos.order'].create({
            'company_id': self.main_pos_config.company_id.id,
            'session_id': session.id,
            'amount_total': 0,
            'amount_paid': 0,
            'amount_tax': 0,
            'amount_return': 0,
        })

        data = order.order_receipt_generate_data()
        self.assertFalse(data['extra_data'].get('order_type_name'))
        html = order.order_receipt_generate_html()
        html = html.decode() if isinstance(html, bytes) else str(html)
        self.assertNotIn('name="order_type"', html)


@tagged('post_install', '-at_install')
class TestPosOrderTypeRestaurantUi(TestFrontendCommon):
    """The button must also work on a restaurant POS."""

    def test_order_type_button_in_restaurant_mode(self):
        delivery = self.env['pos.order.type'].create({'name': 'Delivery'})
        self.main_pos_config.write({
            'is_order_type': True,
            'order_type_ids': [Command.set(delivery.ids)],
        })
        self.main_pos_config.with_user(self.pos_user).open_ui()

        self.start_pos_tour('pos_order_types_restaurant_order_type')
