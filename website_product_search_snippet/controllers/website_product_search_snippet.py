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
from odoo import http
from odoo.http import request


class WebsiteSnippetPage(http.Controller):
    """Controller for setting routes. Pass all categories and
    category wise products as array to a template"""

    @http.route('/category/form', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def category_page(self, **kw):
        """Render specific category and its products on the website."""
        category_id = kw.get('category_id')
        parent_id = kw.get('parent_id')

        category = request.env['product.category'].sudo().browse(
            int(category_id)
        ) if category_id and str(category_id).isdigit() else False
        parent = request.env['product.category'].sudo().browse(
            int(parent_id)
        ) if parent_id and str(parent_id).isdigit() else False

        products = request.env['product.template'].sudo().search([
            ('is_published', '=', True),
            ('sale_ok', '=', True),
            ('categ_id', '=', category.id),
        ]) if category else []

        products_category = request.env['product.template'].sudo().search([
            ('is_published', '=', True),
            ('sale_ok', '=', True),
            ('categ_id', 'child_of', parent.id),
        ]) if parent else []

        values = {
            'category': category,
            'products': products,
            'products_category': products_category,
        }
        return request.render(
            'website_product_search_snippet.category_snippet_img', values)

    @http.route(
        ['/selected/category/result',
         '/selected/category/from/all_category/result'],
        type='http', auth='public', website=True, sitemap=False, cache=300)
    def category_from_all_category_page(self, **kw):
        """Function for rendering specific category and products of that
        category into website"""
        category_id = kw.get('category_id')
        category = request.env['product.category'].sudo().browse(
            int(category_id)
        ) if category_id and str(category_id).isdigit() else False
        products = request.env['product.template'].sudo().search([
            ('is_published', '=', True),
            ('sale_ok', '=', True),
            ('categ_id', '=', category.id),
        ]) if category else []
        values = {
            'category': category,
            'products': products,
            'products_category': [],
        }
        return request.render(
            'website_product_search_snippet'
            '.category_from_all_category_snippet_img', values)

    @http.route('/product/form', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def product_page(self, **kw):
        """Function for rendering specific product into website"""
        product_id = kw.get('product_id')
        products = request.env['product.template'].sudo().search([
            ('id', '=', int(product_id)),
            ('is_published', '=', True),
            ('sale_ok', '=', True),
        ], limit=1) if product_id and str(product_id).isdigit() else False
        values = {'products': products}
        return request.render(
            'website_product_search_snippet.products_snippet_img', values)

    @http.route('/selected/product/from/category', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def selected_product_page(self, **kw):
        """Function for rendering specific product into website"""
        product_id = kw.get('product_id')
        products = request.env['product.template'].sudo().search([
            ('id', '=', int(product_id)),
            ('is_published', '=', True),
            ('sale_ok', '=', True),
        ], limit=1) if product_id and str(product_id).isdigit() else False
        values = {'products': products}
        return request.render(
            'website_product_search_snippet'
            '.selected_products_from_category_snippet_img',
            values)

    @http.route('/all/product/selected/product/details', type='http',
                auth='public', website=True, sitemap=False, cache=300)
    def product_all_page(self, **kw):
        """Function for rendering specific product into website"""
        product_id = kw.get('product_id')
        products = request.env['product.template'].sudo().search([
            ('id', '=', int(product_id)),
            ('is_published', '=', True),
            ('sale_ok', '=', True),
        ], limit=1) if product_id and str(product_id).isdigit() else False
        values = {'products': products}
        return request.render(
            'website_product_search_snippet.all_products_snippet_img', values)

    @http.route('/select/product/from/category', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def product_category_all_page(self, **kw):
        """Function for rendering specific product into website"""
        product_id = kw.get('product_id')
        products = request.env['product.template'].sudo().search([
            ('id', '=', int(product_id)),
            ('is_published', '=', True),
            ('sale_ok', '=', True),
        ], limit=1) if product_id and str(product_id).isdigit() else False
        values = {'products': products}
        return request.render(
            'website_product_search_snippet.products_category_snippet_img',
            values)

    @http.route('/product/form/all/results', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def product_page_result(self):
        """Function for rendering all products into website"""
        values = {
            'products': request.env['product.template'].sudo().search([
                ('is_published', '=', True),
                ('sale_ok', '=', True),
            ])
        }
        return request.render(
            "website_product_search_snippet.product_all_result_template",
            values)

    @http.route('/category/form/all/results', type='http', auth='public',
                website=True, sitemap=False, cache=300)
    def category_page_result(self):
        """Function for rendering all categories into website"""
        excluded = []
        for xmlid in ['product.product_category_goods',
                      'product.product_category_services',
                      'product.product_category_expenses']:
            rec = request.env.ref(xmlid, raise_if_not_found=False)
            if rec:
                excluded.append(rec.id)

        values = {
            'category': request.env['product.category'].sudo().search([
                ('id', 'not in', excluded)
            ])
        }
        return request.render(
            "website_product_search_snippet.category_all_result_template",
            values)

    @http.route('/website_product_search/search_products',
                type='jsonrpc', auth='public', website=True)
    def search_products(self, qry=''):
        """Search products for frontend website search snippet"""
        return request.env['product.template'].sudo().search_products(qry)

    @http.route('/website_product_search/product_category',
                type='jsonrpc', auth='public', website=True)
    def product_category(self, qry=''):
        """Search product categories for frontend website search snippet"""
        return request.env['product.template'].sudo().product_category(qry)
