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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests.common import HttpCase, TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProductSearchModel(TransactionCase):
    """Unit tests for product search and category search model methods."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parent_category = cls.env['product.category'].create({
            'name': 'Test Electronics Parent',
        })
        cls.child_category = cls.env['product.category'].create({
            'name': 'Test Smartphones Child',
            'parent_id': cls.parent_category.id,
        })
        cls.published_product = cls.env['product.template'].create({
            'name': 'Test Published Phone',
            'list_price': 499.0,
            'categ_id': cls.child_category.id,
            'is_published': True,
            'sale_ok': True,
        })
        cls.unpublished_product = cls.env['product.template'].create({
            'name': 'Test Unpublished Tablet',
            'list_price': 299.0,
            'categ_id': cls.child_category.id,
            'is_published': False,
            'sale_ok': True,
        })
        cls.archived_sale_product = cls.env['product.template'].create({
            'name': 'Test NonSale Phone',
            'list_price': 199.0,
            'categ_id': cls.child_category.id,
            'is_published': True,
            'sale_ok': False,
        })

    def test_category_id_computation(self):
        """Test compute method for parent category id."""
        self.published_product._compute_category_id()
        self.assertEqual(
            self.published_product.category_id,
            str(self.parent_category.id),
            "category_id should match parent category's string ID."
        )

    def test_search_products_published_only(self):
        """Test search_products returns only published and saleable items."""
        results = self.env['product.template'].search_products(
            'Test Published Phone'
        )
        self.assertTrue(results, "Published product should be found.")
        self.assertEqual(
            results[0][0],
            'Test Published Phone',
            "Product name should match."
        )
        self.assertEqual(
            results[0][1],
            self.published_product.id,
            "Product ID should match."
        )
        self.assertEqual(
            results[0][2],
            499.0,
            "Product list_price should match."
        )

        unpub_results = self.env['product.template'].search_products(
            'Test Unpublished Tablet'
        )
        self.assertEqual(
            unpub_results,
            [],
            "Unpublished products must not be returned in website search."
        )

        nonsale_results = self.env['product.template'].search_products(
            'Test NonSale Phone'
        )
        self.assertEqual(
            nonsale_results,
            [],
            "Non-sale products must not be returned in website search."
        )

    def test_search_products_empty_query(self):
        """Test search_products with empty or whitespace-only queries."""
        self.assertEqual(
            self.env['product.template'].search_products(''), []
        )
        self.assertEqual(
            self.env['product.template'].search_products('   '), []
        )
        self.assertEqual(
            self.env['product.template'].search_products(None), []
        )

    def test_product_category_search(self):
        """Test product_category returns matching non-excluded categories."""
        results = self.env['product.template'].product_category(
            'Test Smartphones Child'
        )
        self.assertTrue(results, "Child category should be returned.")
        self.assertEqual(
            results[0][0],
            'Test Smartphones Child',
            "Category name should match."
        )
        self.assertEqual(
            results[0][1],
            self.child_category.id,
            "Category ID should match."
        )
        self.assertEqual(
            results[0][2],
            'Test Electronics Parent',
            "Parent category name should match."
        )
        self.assertEqual(
            results[0][3],
            self.parent_category.id,
            "Parent category ID should match."
        )

    def test_product_category_empty_query(self):
        """Test product_category with empty queries."""
        self.assertEqual(self.env['product.template'].product_category(''), [])
        self.assertEqual(
            self.env['product.template'].product_category(None),
            []
        )

    def test_search_all_categories_and_all_categories(self):
        """Test search_all_categories and product_all_categories helpers."""
        all_products = self.env['product.template'].search_all_categories()
        product_ids = [p[1] for p in all_products]
        self.assertIn(
            self.published_product.id,
            product_ids,
            "Published product should be in search_all_categories."
        )
        self.assertNotIn(
            self.unpublished_product.id,
            product_ids,
            "Unpublished product must not be in search_all_categories."
        )
        self.assertNotIn(
            self.archived_sale_product.id,
            product_ids,
            "Non-sale product must not be in search_all_categories."
        )

        all_categs = self.env['product.template'].product_all_categories()
        categ_ids = [c[1] for c in all_categs]
        self.assertIn(
            self.child_category.id,
            categ_ids,
            "Child category should be in product_all_categories."
        )


@tagged('post_install', '-at_install')
class TestProductSearchController(HttpCase):
    """Test HTTP and JSON-RPC routes for website product search snippet."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category = cls.env['product.category'].create({
            'name': 'Test Snippet Controller Category',
        })
        cls.product = cls.env['product.template'].create({
            'name': 'Test Snippet Controller Product',
            'list_price': 99.0,
            'categ_id': cls.category.id,
            'is_published': True,
            'sale_ok': True,
        })

    def test_jsonrpc_search_routes(self):
        """Test JSON-RPC search endpoints."""
        res_prod = self.make_jsonrpc_request(
            '/website_product_search/search_products',
            {'qry': 'Test Snippet Controller Product'}
        )
        self.assertIsInstance(
            res_prod, list,
            "search_products response must be a list."
        )
        self.assertTrue(
            any(p[1] == self.product.id for p in res_prod),
            "Expected product should be found in JSON-RPC response."
        )

        res_cat = self.make_jsonrpc_request(
            '/website_product_search/product_category',
            {'qry': 'Test Snippet Controller Category'}
        )
        self.assertIsInstance(
            res_cat, list,
            "product_category response must be a list."
        )
        self.assertTrue(
            any(c[1] == self.category.id for c in res_cat),
            "Expected category should be found in JSON-RPC response."
        )

    def test_http_pages_status_codes(self):
        """Verify that all public snippet pages return HTTP 200 OK."""
        routes = [
            f'/product/form?product_id={self.product.id}',
            '/product/form/all/results',
            f'/category/form?category_id={self.category.id}',
            '/category/form/all/results',
            f'/selected/category/result?category_id={self.category.id}',
            f'/selected/product/from/category?product_id={self.product.id}',
            (
                '/all/product/selected/product/details?'
                f'product_id={self.product.id}'
            ),
            f'/select/product/from/category?product_id={self.product.id}',
        ]
        for route in routes:
            response = self.url_open(route)
            self.assertEqual(
                response.status_code,
                200,
                f"Route {route} should return HTTP 200 status code."
            )
