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

from unittest.mock import MagicMock, patch

from werkzeug.datastructures import MultiDict

from odoo.tests import TransactionCase
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.website_slides.controllers.main import WebsiteSlides
from ..controllers.courses import SlidesTagFilterController
from ..controllers.website_sale import MyWebsiteSale

from .common import EducationalData, edu_tagged

SALE = 'odoo.addons.theme_educational.controllers.website_sale.request'
SLIDES = 'odoo.addons.theme_educational.controllers.courses.request'


def body(result):
    """Route wrappers turn a returned string into a Response."""
    return result.get_data(as_text=True) if hasattr(result, 'get_data') else result


def fake_request(args=None, session=None, env=None):
    request = MagicMock()
    request.session = {} if session is None else session
    request.httprequest.args = MultiDict(args or [])
    if env is not None:
        request.env = env
    return request


@edu_tagged
class TestShopLogic(EducationalData, TransactionCase):
    """Unit tests of the website_sale controller override (no HTTP)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_edu_data()
        cls.controller = MyWebsiteSale()

    def test_update_recently_viewed_keeps_latest(self):
        request = fake_request()
        with patch(SALE, request):
            for product_id in (1, 2, 3, 4):
                self.controller._update_recently_viewed_products(product_id)
        self.assertEqual(request.session['recently_viewed_products'], [2, 3, 4])

    def test_update_recently_viewed_moves_to_end(self):
        request = fake_request(session={'recently_viewed_products': [1, 2, 3]})
        with patch(SALE, request):
            self.controller._update_recently_viewed_products(1)
        self.assertEqual(request.session['recently_viewed_products'], [2, 3, 1])

    def test_selected_category_ids_ignores_garbage(self):
        request = fake_request(args=[('category_ids[]', '4'), ('category_ids[]', 'x')])
        with patch(SALE, request):
            self.assertEqual(self.controller._get_selected_category_ids(), [4])

    def test_is_recent_filter(self):
        with patch(SALE, fake_request(args=[('recent', '1')])):
            self.assertTrue(self.controller._is_recent_filter())
        with patch(SALE, fake_request(args=[('recent', '0')])):
            self.assertFalse(self.controller._is_recent_filter())

    def _lookup(self, request):
        products = self.product | self.other_product
        with patch(SALE, request), patch.object(
            WebsiteSale, '_shop_lookup_products', return_value=('fuzzy', 2, products),
        ):
            return self.controller._shop_lookup_products({}, {}, '', self.website)

    def test_lookup_without_filter(self):
        fuzzy, count, products = self._lookup(fake_request())
        self.assertEqual((fuzzy, count), ('fuzzy', 2))
        self.assertEqual(products, self.product | self.other_product)

    def test_lookup_category_filter(self):
        request = fake_request(args=[('category_ids[]', str(self.category.id))])
        _fuzzy, count, products = self._lookup(request)
        self.assertEqual(count, 1)
        self.assertEqual(products, self.product)

    def test_lookup_recent_filter(self):
        request = fake_request(
            args=[('recent', '1')],
            session={'recently_viewed_products': [self.other_product.id]},
        )
        _fuzzy, count, products = self._lookup(request)
        self.assertEqual(count, 1)
        self.assertEqual(products, self.other_product)

    def test_additional_shop_values(self):
        env = MagicMock()
        env.__getitem__.side_effect = lambda model: self.env[model]
        env.website = self.website
        request = fake_request(
            args=[('recent', '1'), ('category_ids[]', str(self.category.id))],
            session={'recently_viewed_products': [self.product.id]},
            env=env,
        )
        with patch(SALE, request), patch.object(
            WebsiteSale, '_get_additional_shop_values', return_value={},
        ):
            values = self.controller._get_additional_shop_values({})
        self.assertTrue(values['is_recent_filter'])
        self.assertTrue(values['has_recently_viewed'])
        self.assertEqual(values['selected_category_ids_all'], [self.category.id])
        self.assertIn(self.category, values['all_categories'])
        self.assertEqual(values['recently_viewed_products'], self.product)

    def test_product_route_records_view(self):
        request = fake_request()
        with patch(SALE, request), patch.object(
            WebsiteSale, 'product', return_value='rendered',
        ):
            # call the undecorated method: the routing map is not built in unit tests
            result = self.controller.product.__wrapped__(self.controller, self.product)
        self.assertEqual(result, 'rendered')
        self.assertEqual(request.session['recently_viewed_products'], [self.product.id])


@edu_tagged
class TestSlidesLogic(EducationalData, TransactionCase):
    """Unit tests of the website_slides controller override (no HTTP)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._create_edu_data()
        cls.controller = SlidesTagFilterController()

    def test_recently_viewed_ids_formats(self):
        for stored, expected in (
            ([1, '2', 'x'], [1, 2]),
            ('3,4,x', [3, 4]),
            (None, []),
            (12, []),
        ):
            with self.subTest(stored=stored), patch(
                SLIDES, fake_request(session={'recently_viewed_slides': stored}),
            ):
                self.assertEqual(self.controller._get_recently_viewed_channel_ids(), expected)

    def test_update_recently_viewed_limit_and_order(self):
        request = fake_request()
        with patch(SLIDES, request):
            for channel_id in range(1, 8):
                self.controller._update_recently_viewed_slides(channel_id)
            self.controller._update_recently_viewed_slides(5)
        self.assertEqual(request.session['recently_viewed_slides'], [5, 7, 6, 4, 3])

    def test_channel_route_records_view(self):
        request = fake_request()
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'channel', return_value='rendered',
        ):
            result = self.controller.channel.__wrapped__(self.controller, self.channel)
        self.assertEqual(result, 'rendered')
        self.assertEqual(request.session['recently_viewed_slides'], [self.channel.id])

    def test_channel_route_with_channel_id_kwarg(self):
        request = fake_request()
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'channel', return_value='rendered',
        ):
            self.controller.channel.__wrapped__(
                self.controller, channel=False, channel_id=self.channel.id)
        self.assertEqual(request.session['recently_viewed_slides'], [self.channel.id])

    def test_channel_route_without_channel_records_nothing(self):
        request = fake_request()
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'channel', return_value='rendered',
        ):
            result = self.controller.channel.__wrapped__(self.controller, channel=False)
        self.assertEqual(result, 'rendered')
        self.assertNotIn('recently_viewed_slides', request.session)

    def test_slide_view_without_channel_records_nothing(self):
        slide = MagicMock()
        slide.channel_id = self.env['slide.channel']   # empty recordset is falsy
        request = fake_request()
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'slide_view', return_value='rendered',
        ):
            result = self.controller.slide_view.__wrapped__(self.controller, slide)
        self.assertEqual(result, 'rendered')
        self.assertNotIn('recently_viewed_slides', request.session)

    def test_channel_values_add_recently_viewed(self):
        env = MagicMock()
        env.__getitem__.side_effect = lambda model: self.env[model]
        request = fake_request(
            session={'recently_viewed_slides': [self.channel.id]}, env=env)
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'slides_channel_values', return_value={'channels': []},
        ):
            values = self.controller.slides_channel_values()
        self.assertEqual(values['recently_viewed_channels'], self.channel)

    def test_slide_view_route_records_view(self):
        slide = self.env['slide.slide'].create({
            'name': 'Edu Slide',
            'channel_id': self.channel.id,
            'slide_category': 'article',
            'is_published': True,
        })
        request = fake_request()
        with patch(SLIDES, request), patch.object(
            WebsiteSlides, 'slide_view', return_value='rendered',
        ):
            result = self.controller.slide_view.__wrapped__(self.controller, slide)
        self.assertEqual(result, 'rendered')
        self.assertEqual(request.session['recently_viewed_slides'], [self.channel.id])
