# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo.tests import tagged

from .common import LegoHttpCase


@tagged('post_install', '-at_install')
class TestDealOfTheWeek(LegoHttpCase):
    """ /get_deal_of_the_week feeds the "Deals of the week" snippet. """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Product = cls.env['product.template']
        cls.deal = Product.create({
            'name': 'Lego Test Deal', 'list_price': 25.0,
            'deal_check': True, 'website_published': True,
        })
        cls.unpublished_deal = Product.create({
            'name': 'Lego Unpublished Deal', 'list_price': 30.0,
            'deal_check': True, 'website_published': False,
        })
        cls.plain_product = Product.create({
            'name': 'Lego Plain Product', 'list_price': 10.0,
            'deal_check': False, 'website_published': True,
        })

    def test_only_published_deals_are_returned(self):
        ids = [p['id'] for p in self._rpc('/get_deal_of_the_week')]
        self.assertIn(self.deal.id, ids)
        self.assertNotIn(self.unpublished_deal.id, ids, "unpublished deals must stay hidden")
        self.assertNotIn(self.plain_product.id, ids, "products without deal_check must not be listed")

    def test_returned_fields(self):
        result = self._rpc('/get_deal_of_the_week')
        product = next(p for p in result if p['id'] == self.deal.id)
        self.assertEqual(product['display_name'], 'Lego Test Deal')
        self.assertEqual(product['list_price'], 25.0)
        # the snippet links to the product through website_url
        self.assertTrue(product['website_url'])
        # no heavy binary fields in the payload
        self.assertNotIn('image_1920', product)

    def test_limit(self):
        self.env['product.template'].create([{
            'name': f'Lego Bulk Deal {i}', 'list_price': 5.0,
            'deal_check': True, 'website_published': True,
        } for i in range(12)])
        self.assertLessEqual(len(self._rpc('/get_deal_of_the_week')), 9)
