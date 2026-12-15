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
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestTopSellingProductInCategory(HttpCase):
    """Tests for the top-selling products snippet: the JSON-RPC controller,
    the inherited shop breadcrumb and the front-end interaction (tour)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('base.default_website')
        Category = cls.env['product.public.category']
        # Lowercase, space-free names keep the category slug canonical, so the
        # "View All" link does not get redirected and loses its query string.
        cls.cat_small = Category.create({
            'name': 'tspsmall',
            'website_id': cls.website.id,
        })
        cls.cat_big = Category.create({'name': 'tspbig'})
        cls.cat_unsold = Category.create({'name': 'tspunsold'})

        Template = cls.env['product.template']

        def make(name, category, published=True):
            return Template.create({
                'name': name,
                'type': 'consu',
                'sale_ok': True,
                'list_price': 10.0,
                'is_published': published,
                'public_categ_ids': [(6, 0, category.ids)],
            })

        cls.small_products = make('TSP Small 1', cls.cat_small) | make(
            'TSP Small 2', cls.cat_small)
        # Five products: more than one carousel slide of four.
        cls.big_products = Template.browse()
        for index in range(1, 6):
            cls.big_products |= make(f'TSP Big {index}', cls.cat_big)
        cls.unsold_product = make('TSP Unsold', cls.cat_unsold)
        cls.unpublished_product = make(
            'TSP Unpublished', cls.cat_small, published=False)

        sold = cls.small_products | cls.big_products | cls.unpublished_product
        partner = cls.env['res.partner'].create({'name': 'TSP Customer'})
        order = cls.env['sale.order'].create({
            'partner_id': partner.id,
            'order_line': [(0, 0, {
                'product_id': template.product_variant_id.id,
                'product_uom_qty': 2,
            }) for template in sold],
        })
        order.action_confirm()

    # ------------------------------------------------------------------
    # Controller: /top_products/categories
    # ------------------------------------------------------------------
    def test_01_products_categories_public_route(self):
        """Public visitors get sold, published products and their categories."""
        products, categories, current_website = self.make_jsonrpc_request(
            '/top_products/categories')

        product_names = {product['name'] for product in products}
        self.assertTrue(
            set((self.small_products | self.big_products).mapped('name'))
            <= product_names,
            'Every published product that was sold must be returned.')
        self.assertNotIn(self.unsold_product.name, product_names,
                         'Products that were never sold must be filtered out.')
        self.assertNotIn(self.unpublished_product.name, product_names,
                         'Unpublished products must be filtered out.')
        for product in products:
            self.assertGreaterEqual(product['sales_count'], 1)
            self.assertEqual(
                set(product),
                {'id', 'name', 'public_categ_ids', 'website_id', 'sales_count'})

        sold_big = next(p for p in products if p['name'] == 'TSP Big 1')
        self.assertEqual(sold_big['sales_count'], 2.0)
        self.assertEqual(sold_big['public_categ_ids'], self.cat_big.ids)

        category_ids = {category['id'] for category in categories}
        self.assertIn(self.cat_small.id, category_ids)
        self.assertIn(self.cat_big.id, category_ids)
        self.assertNotIn(self.cat_unsold.id, category_ids,
                         'Categories without sold products must not appear.')
        small = next(c for c in categories if c['id'] == self.cat_small.id)
        self.assertEqual(small['name'], 'tspsmall')
        self.assertEqual(small['website_id'][0], self.website.id)
        big = next(c for c in categories if c['id'] == self.cat_big.id)
        self.assertFalse(big['website_id'])
        # Third element is the website value handed to the snippet template.
        self.assertEqual(current_website, self.website.id)

    def test_02_products_categories_authenticated(self):
        """A logged-in portal user gets the same, sudo-computed result."""
        public_result = self.make_jsonrpc_request('/top_products/categories')
        new_test_user(self.env, login='tsp_portal', groups='base.group_portal')
        self.authenticate('tsp_portal', 'tsp_portal')
        portal_result = self.make_jsonrpc_request('/top_products/categories')
        self.assertEqual(portal_result, public_result)

    # ------------------------------------------------------------------
    # Inherited template: website_sale.products_breadcrumb
    # ------------------------------------------------------------------
    def _category_url(self, category):
        return f'/shop/category/{category.name}-{category.id}'

    def test_03_breadcrumb_default(self):
        """Without from_view_all the breadcrumb links to Home and /shop."""
        response = self.url_open(self._category_url(self.cat_small))
        self.assertEqual(response.status_code, 200)
        self.assertIn('<a href="/">Home</a>', response.text)
        self.assertIn('href="/shop" id="breadcrumb-link"', response.text)
        self.assertNotIn('window.history.back()', response.text)

    def test_04_breadcrumb_from_view_all_with_referer(self):
        """Coming from View All, the breadcrumb points back to the referer."""
        response = self.url_open(
            self._category_url(self.cat_small) + '?from_view_all=true',
            headers={'Referer': f'{self.base_url()}/top-sellers'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('href="javascript: window.history.back()"',
                      response.text)
        self.assertIn('Top-sellers', response.text)
        self.assertIn('<a href="/">Home</a>', response.text)
        self.assertNotIn('href="/shop" id="breadcrumb-link"', response.text)

    def test_05_breadcrumb_from_view_all_without_referer(self):
        """from_view_all without a referer falls back to the default link."""
        response = self.url_open(
            self._category_url(self.cat_small) + '?from_view_all=true')
        self.assertEqual(response.status_code, 200)
        self.assertIn('href="/shop" id="breadcrumb-link"', response.text)
        self.assertNotIn('window.history.back()', response.text)

    # ------------------------------------------------------------------
    # Front end: snippet interaction (top_selling_products.js)
    # ------------------------------------------------------------------
    def test_06_snippet_tour(self):
        """The snippet renders categories, a carousel and working links."""
        self.env['website.page'].create({
            'name': 'Top Sellers',
            'url': '/top-sellers',
            'type': 'qweb',
            'website_id': self.website.id,
            'is_published': True,
            'arch': """
                <t name="Top Sellers" t-name="top_selling_product_in_category.test_page">
                    <t t-call="website.layout">
                        <div id="wrap">
                            <t t-call="top_selling_product_in_category.products_category_wise"/>
                        </div>
                    </t>
                </t>
            """,
        })
        self.start_tour('/top-sellers', 'top_selling_product_in_category_tour')
