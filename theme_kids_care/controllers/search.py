# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Technologies (<https://www.cybrosys.com>)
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
from markupsafe import Markup
import re

from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.addons.website_sale.controllers.website import Website


HTML_FIELDS = ('description', 'detail', 'detail_extra', 'detail_strike', 'extra_link', 'name')


class KidsCareSearch(Website):
    """Keep the Odoo 19 search list while using Odoo 20's search API."""

    @http.route()
    def autocomplete(self, search_type=None, term=None, order=None, offset=0,
                     limit=5, max_nb_chars=999, options=None):
        data = super().autocomplete(search_type, term, order, offset, limit, max_nb_chars, options)
        if not (options or {}).get('kidsCareSearch'):
            return data
        groups = data.get('results') or {}
        if not isinstance(groups, dict):
            return data
        for row in groups.get('product_public_category', {}).get('data', []):
            # 19.0 categories use a folder, without product images or prices.
            row.update(image_url='', description='', search_item_metadata='', detail='',
                       detail_strike='', extra_link='', _icon='folder')
        product_rows = groups.get('product_template', {}).get('data', [])
        rows_by_id = {}
        for row in product_rows:
            match = re.match(r'/web/image/product.template/(\d+)/', row.get('image_url', ''))
            if match:
                rows_by_id[int(match[1])] = row
        products = self.env['product.template'].browse(list(rows_by_id)).exists()
        website = self.env.website
        prices = products._kids_care_get_sales_prices(website)
        monetary = self.env['ir.qweb.field.monetary']
        for product in products:
            row = rows_by_id[product.id]
            vals = prices[product.id]
            if row.get('search_item_metadata'):
                row['detail'] = monetary.value_to_html(vals['price_reduce'], {'display_currency': website.currency_id})
                if vals.get('base_price', 0) > vals['price_reduce']:
                    row['detail_strike'] = monetary.value_to_html(
                        vals['base_price'],
                        {'display_currency': website.currency_id})
            category = product.public_categ_ids.filtered_domain(website.website_domain())[:1]
            if category:
                row['extra_link'] = category.name
                row['extra_link_url'] = category.website_url
        data['parts'].update(detail=True, extra_link=True)
        return data

    @http.route([
        '/website/search',
        '/website/search/page/<int:page>',
        '/website/search/<string:search_type>',
        '/website/search/<string:search_type>/page/<int:page>',
    ], type='http', auth='public', website=True, sitemap=False, readonly=True)
    def hybrid_list(self, page=1, search='', search_type='all', **kwargs):
        values = {'search': search, 'results': [], 'parts': {}, 'pager': None,
                  'fuzzy_search': False, 'search_count': 0}
        if search:
            options = self._get_hybrid_search_options(**kwargs)
            options.update(displayImage=True, displayDescription=True,
                           displayExtraLink=True, displayDetail=True,
                           renderTemplate=False, kidsCareSearch=True)
            step = 50
            page = max(1, int(page))
            data = self.autocomplete(
                search_type=search_type, term=search, order='name asc',
                offset=(page - 1) * step, limit=step, max_nb_chars=200, options=options,
            )
            pager = portal_pager(
                url='/website/search/%s' % search_type,
                url_args={'search': search}, total=data['results_count'], page=page, step=step,
            )
            if pager['offset'] != (page - 1) * step:
                data = self.autocomplete(
                    search_type=search_type, term=search, order='name asc',
                    offset=pager['offset'], limit=step, max_nb_chars=200, options=options,
                )
            groups = data.get('results') or {}
            results = groups if isinstance(groups, list) else [
                result for group in groups.values() for result in group.get('data', [])
            ]
            if search_type == 'all':
                results.sort(key=lambda row: Markup(row.get('name', '')).striptags().strip())
            # Native autocomplete escapes/highlights these fields before returning
            # them. Preserve that markup as the original 19.0 search page did.
            for result in results:
                is_category = (
                    result.get('_icon') == 'folder'
                    or result.get('website_url', '').startswith('/shop/category/'))
                if is_category:
                    result.update(
                        image_url='', description='',
                        search_item_metadata='', detail='',
                        detail_strike='', extra_link='')
                else:
                    result['detail'] = result.get('detail') or result.get('search_item_metadata')
                result['description'] = result.get('description') or result.get('description_sale')
                for field in HTML_FIELDS:
                    if result.get(field):
                        result[field] = Markup(result[field])
            values.update(results=results, parts=data.get('parts', {}), pager=pager,
                          fuzzy_search=data.get('fuzzy_search'), search_count=data['results_count'])
        return request.render('theme_kids_care.search_results', values)
