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
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestFlockInput(TransactionCase):

    def test_farm_user_records_feed(self):
        user = new_test_user(self.env, login='agri_farm_user', groups='agriculture_basic.group_agri_user')
        farm = self.env['agriculture.farm'].create({'name': 'Feed Farm', 'user_ids': [(4, user.id)]})
        flock = self.env['agriculture.flock'].create(
            {'farm_id': farm.id, 'species': 'goat', 'initial_count': 10})
        flock.action_start()
        feed = self.env['product.product'].create(
            {'name': 'Feed', 'is_storable': True, 'agri_type': 'feed', 'standard_price': 10})
        self.env['stock.quant']._update_available_quantity(feed, farm.warehouse_id.lot_stock_id, 50)

        form = Form(self.env['agriculture.flock.input'].with_user(user))
        form.flock_id = flock.with_user(user)
        form.product_id = feed.with_user(user)
        form.qty = 2
        record = form.save()
        self.assertEqual((record.state, record.cost), ('draft', 0))
        self.assertFalse(record.sudo().move_ids)
        record.action_done()
        self.assertEqual(record.cost, 20)
        self.assertTrue(record.sudo().move_ids)
        flock.invalidate_recordset()
        self.assertEqual(flock.total_cost, 20)
