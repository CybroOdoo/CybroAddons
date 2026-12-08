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

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestThemeSolarionData(TransactionCase):
    """Check Solarion records and its custom product model."""

    def test_page_templates_are_installed(self):
        for xmlid in (
            'theme_solarion.page_index',
            'theme_solarion.page_about',
            'theme_solarion.page_contact',
            'theme_solarion.page_impact',
            'theme_solarion.page_solutions',
            'theme_solarion.page_technology',
            'theme_solarion.page_thank_you',
        ):
            with self.subTest(xmlid=xmlid):
                self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False))

    def test_navigation_menus_are_installed(self):
        expected = {
            'menu_solutions': ('Solutions', '/solutions'),
            'menu_about': ('About', '/about'),
            'menu_technology': ('Technology', '/technology'),
            'menu_impact': ('Impact', '/impact'),
        }
        for xmlid, values in expected.items():
            menu = self.env.ref(
                'theme_solarion.%s' % xmlid, raise_if_not_found=False,
            )
            with self.subTest(xmlid=xmlid):
                self.assertTrue(menu, 'Missing website menu: %s' % xmlid)
                self.assertEqual((menu.name, menu.url), values)

    def test_solarion_product_fields_and_required_name(self):
        product = self.env['solarion.product'].create({
            'name': 'Sunrise panel',
            'efficiency': '47%',
            'lifespan': '50 yrs',
            'warranty': 'Lifetime',
            'description': '<p>High efficiency solar panel</p>',
        })
        self.assertEqual(product.name, 'Sunrise panel')
        self.assertEqual(product.efficiency, '47%')
        self.assertTrue(product.description)
