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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import json
from unittest.mock import patch

from odoo.addons.http_routing.models.ir_http import slug
from odoo.tests import HttpCase, tagged

from ..controllers.theme_velora import ThemeVeloraController


@tagged('post_install', '-at_install')
class TestThemeVeloraControllers(HttpCase):
    """Test theme_velora controllers and website pages rendering."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env['website'].get_current_website()
        theme_module = cls.env['ir.module.module'].search([('name', '=', 'theme_velora')], limit=1)
        theme_module._theme_load(cls.website)
        cls.env.cr.commit()

    def test_ourstory_page_returns_200(self):
        """Ensure /ourstory endpoint renders successfully."""
        response = self.url_open('/ourstory')
        self.assertEqual(response.status_code, 200)

    def test_collections_page_returns_200(self):
        """Ensure /collections endpoint renders successfully."""
        response = self.url_open('/collections')
        self.assertEqual(response.status_code, 200)

    def test_bestsellers_page_returns_200(self):
        """Ensure /bestsellers endpoint renders successfully."""
        response = self.url_open('/bestsellers')
        self.assertEqual(response.status_code, 200)

    def test_velora_cart_drawer_returns_200(self):
        """Ensure /velora/cart endpoint renders successfully."""
        response = self.url_open('/velora/cart')
        self.assertEqual(response.status_code, 200)

    def test_shop_confirmation_without_order_redirects(self):
        """Visiting /shop/confirmation without a sale order redirects to /shop."""
        response = self.url_open('/shop/confirmation')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith('/shop'))

    def test_velora_bestsellers_json_route(self):
        """Test /velora/bestsellers JSON route returns serialized product list."""
        response = self.url_open(
            '/velora/bestsellers',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        res_data = response.json()
        self.assertIn('result', res_data)
        self.assertIsInstance(res_data['result'], list)

    def test_velora_page_bestsellers_json_route(self):
        """Test /velora/page-bestsellers JSON route returns at most 3 products."""
        response = self.url_open(
            '/velora/page-bestsellers',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {}}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        res_data = response.json()
        self.assertIn('result', res_data)
        self.assertIsInstance(res_data['result'], list)
        self.assertLessEqual(len(res_data['result']), 3)

    def test_collections_page_categories_rendered(self):
        """Ensure /collections renders with resolved category links."""
        response = self.url_open('/collections')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/shop', response.content)

    def test_collection_links_redirect_to_the_matching_shop_category(self):
        """Static collection links resolve to their corresponding category."""
        category_paths = {
            'men': 'public_category_men',
            'women': 'public_category_women',
            'unisex': 'public_category_unisex',
            'gift-sets': 'public_category_giftsets',
            'limited-editions': 'public_category_limited_editions',
        }
        for collection_key, category_xmlid in category_paths.items():
            category = self.env.ref('theme_velora.{}'.format(category_xmlid))
            response = self.url_open('/collections/{}'.format(collection_key))
            self.assertEqual(response.status_code, 200)
            self.assertTrue(
                response.url.endswith('/shop/category/{}'.format(slug(category))),
                'Expected %s to land on the %s shop category, got %s'
                % (collection_key, category.name, response.url),
            )

    def test_unknown_collection_link_falls_back_to_collections_page(self):
        """Invalid collection keys retain a safe, navigable destination."""
        response = self.url_open('/collections/not-a-collection')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.url.endswith('/collections'))

    def test_homepage_collections_category_links(self):
        """Ensure homepage and footer render with resolved category links."""
        response = self.url_open('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'/shop', response.content)



    def test_wishlist_ids_and_remove_round_trip(self):
        """A visitor can list their wishlist and drop a single item from it."""
        self.authenticate('admin', 'admin')
        product = self.env['product.product'].search(
            [('website_published', '=', True)], limit=1)
        if not product:
            product = self.env['product.product'].create({
                'name': 'Velora test fragrance',
                'website_published': True,
                'list_price': 120.0,
            })
        wish = self.env['product.wishlist'].create({
            'partner_id': self.env.ref('base.user_admin').partner_id.id,
            'product_id': product.id,
            'website_id': self.website.id,
            'currency_id': self.website.currency_id.id,
            'price': product.lst_price,
        })

        listed = self._call_json('/velora/wishlist/ids')
        self.assertIn(
            wish.id, [entry['wish_id'] for entry in listed],
            'The wishlist route must return the visitor\'s own item.')

        self.assertTrue(
            self._call_json('/velora/wishlist/remove', {'wish_id': wish.id}))
        self.assertFalse(wish.exists(), 'Removing must unlink the record.')

        remaining = self._call_json('/velora/wishlist/ids')
        self.assertNotIn(wish.id, [entry['wish_id'] for entry in remaining])

    def test_wishlist_remove_ignores_someone_elses_item(self):
        """A guessed id belonging to another visitor must not be unlinked."""
        self.authenticate('admin', 'admin')
        product = self.env['product.product'].search(
            [('website_published', '=', True)], limit=1)
        other_partner = self.env['res.partner'].create(
            {'name': 'Velora other visitor'})
        foreign_wish = self.env['product.wishlist'].create({
            'partner_id': other_partner.id,
            'product_id': product.id,
            'website_id': self.website.id,
            'currency_id': self.website.currency_id.id,
            'price': product.lst_price,
        })

        self._call_json(
            '/velora/wishlist/remove', {'wish_id': foreign_wish.id})

        self.assertTrue(
            foreign_wish.exists(),
            'The route must only ever unlink items from current().')

    def test_confirmation_page_is_themed_by_velora(self):
        """The confirmation page is themed through website_sale.confirmation.

        The theme deliberately does not own the /shop/confirmation route:
        website_sale serves it from `sale_last_order_id` (the paid order),
        not from the live cart.  Velora layers its look on by inheriting
        the core template, so that is what has to stay wired up.
        """
        velora_view = self.env.ref('theme_velora.velora_confirmation')

        self.assertEqual(
            velora_view.inherit_id,
            self.env.ref('website_sale.confirmation'),
            'Velora must extend the core confirmation template.')
        self.assertTrue(velora_view.active)

    def test_shop_confirmation_route_stays_with_website_sale(self):
        """Velora must not shadow the core confirmation route.

        Owning it would render the unpaid cart as a confirmed order.
        """
        routes = [
            rule
            for name in dir(ThemeVeloraController)
            for rule in getattr(
                getattr(ThemeVeloraController, name), 'routing', {},
            ).get('routes', [])
        ]

        self.assertNotIn('/shop/confirmation', routes)

    def test_bestsellers_fall_back_to_published_products(self):
        """A shop with no confirmed sales still fills the widget."""
        payload = self._call_json('/velora/bestsellers')

        published = self.env['product.product'].search_count(
            [('website_published', '=', True), ('active', '=', True)])
        self.assertEqual(len(payload), min(8, published))
        for entry in payload:
            self.assertTrue(entry['price_display'])
            self.assertTrue(entry['url'])

    def test_bestsellers_fill_up_when_the_shop_has_no_sales(self):
        """A brand new shop still returns a full widget from published stock.

        Patches the sales ranking away so the top-up branch is the only
        thing that can populate the grid.
        """
        published = self.env['product.product'].search_count(
            [('website_published', '=', True), ('active', '=', True)])

        with patch.object(
            type(self.env['sale.order.line']), 'read_group',
            return_value=[],
        ):
            payload = self._call_json('/velora/bestsellers')

        self.assertEqual(
            len(payload), min(8, published),
            'Without any confirmed sale the grid must fall back to '
            'published products instead of coming back empty.')

    def _call_json(self, route, params=None):
        """Call a JSON route and return its result, failing loudly on error."""
        response = self.url_open(
            route,
            data=json.dumps(
                {'jsonrpc': '2.0', 'method': 'call', 'params': params or {}}),
            headers={'Content-Type': 'application/json'},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertNotIn('error', body, body.get('error'))
        return body['result']
