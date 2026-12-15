# -*- coding: utf-8 -*-
#################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged('post_install', '-at_install')
class TestPosThemeSapphire(TestPointOfSaleHttpCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        category = cls.env['pos.category'].create({'name': 'Sapphire Category'})
        cls.env['product.product'].create({
            'name': 'Sapphire Product',
            'available_in_pos': True,
            'list_price': 10.0,
            'taxes_id': False,
            'pos_categ_ids': [(4, category.id)],
        })

    def _run_tour(self, tour_name, user=None):
        user = user or self.pos_user
        self.main_pos_config.with_user(user).open_ui()
        self.start_pos_tour(tour_name, login=user.login)

    def test_product_screen_layout(self):
        self._run_tour('sapphire_layout_tour')

    def test_sidebar_icons_render(self):
        self._run_tour('sapphire_icons_tour')

    def test_sidebar_actions(self):
        # Cash In/Out needs a POS manager (or invoicing) user
        self._run_tour('sapphire_actions_tour', user=self.pos_admin)

    def test_cashier_without_cash_move_permission(self):
        self._run_tour('sapphire_no_cash_move_tour')

    def test_partner_list_create_button(self):
        self._run_tour('sapphire_partner_tour')

    def test_mobile_layout(self):
        self.browser_size = '375x667'
        self.touch_enabled = True
        self._run_tour('sapphire_mobile_tour')
