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

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.theme_reflect.controllers.theme_reflect import (
    ReflectProductWishlist,
)
from odoo.tests import new_test_user, tagged

from .common import ReflectCommon

REMOVE_URL = '/shop/new/wishlist/remove'


@tagged('post_install', '-at_install')
class TestNewInWishlistRemove(ReflectCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.variant = cls._create_product('Reflect Wish').product_variant_id
        cls.other = cls._create_product('Reflect Other').product_variant_id

    def _create_wish(self, variant, partner_id=False):
        return self.env['product.wishlist'].sudo().create({
            'product_id': variant.id,
            'website_id': self.website.id,
            'price': variant.list_price,
            'partner_id': partner_id,
        })

    def _seed_session_wishes(self, *variants):
        wishes = self.env['product.wishlist'].browse(
            [self._create_wish(variant).id for variant in variants]
        )
        self.update_session(wishlist_ids=wishes.ids)
        return wishes

    def _remove(self, product_id):
        return self.make_jsonrpc_request(REMOVE_URL, {'product_id': product_id})

    def _wishes(self, *variants):
        return self.env['product.wishlist'].sudo().search(
            [('product_id', 'in', [v.id for v in variants])])

    def test_public_user_removes_only_requested_product(self):
        self.authenticate(None, None)
        self._seed_session_wishes(self.variant, self.other)
        self.assertTrue(self._remove(self.variant.id))
        self.assertEqual(self._wishes(self.variant, self.other).product_id, self.other)

    def test_logged_in_user_with_string_id(self):
        portal_user = new_test_user(
            self.env, login='reflect_portal', password='reflect_portal',
            groups='base.group_portal')
        self._create_wish(self.variant, partner_id=portal_user.partner_id.id)
        with MockRequest(self.env(user=portal_user), website=self.website):
            self.assertTrue(
                ReflectProductWishlist().shop_new_wishlist_remove(str(self.variant.id))
            )
        self.assertFalse(self._wishes(self.variant))

        designer_user = new_test_user(
            self.env, login='reflect_designer', password='reflect_designer',
            groups='base.group_user,website.group_website_designer')
        self._create_wish(self.other, partner_id=designer_user.partner_id.id)
        self.authenticate('reflect_designer', 'reflect_designer')
        self.assertTrue(self._remove(str(self.other.id)))
        self.assertFalse(self._wishes(self.other))

    def test_product_not_in_wishlist(self):
        self.authenticate(None, None)
        self._seed_session_wishes(self.other)
        self.assertTrue(self._remove(self.variant.id))
        self.assertTrue(self._wishes(self.other))
