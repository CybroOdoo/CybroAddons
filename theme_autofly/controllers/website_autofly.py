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


def _to_int(value):
    """Return the value as int, or None when it is not a valid number."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_float(value):
    """Return the value as float, or None when it is not a valid number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class WebsiteAutoFly(http.Controller):
    """Controller used to fetch product related data and also for about page,
     portfolio page, team page, service page."""

    @http.route('/about', website=True, type='http', auth='public')
    def about_page(self):
        """Render the about page."""
        return request.render('theme_autofly.autofly_about_page')

    @http.route('/portfolio', website=True, type='http', auth='public')
    def portfolio_page(self):
        """Render the portfolio page."""
        return request.render('theme_autofly.autofly_portfolio_page')

    @http.route('/team', website=True, type='http', auth='public')
    def team_page(self):
        """Render the team page."""
        return request.render('theme_autofly.autofly_team_page')

    @http.route('/service', website=True, type='http', auth='public')
    def service_page(self):
        """Render the service page."""
        return request.render('theme_autofly.service_page')

    @http.route('/blog_snippet', auth="public", type='jsonrpc')
    def latest_blog(self):
        """Return the data for dynamic blog snippet."""
        return request.env['blog.post'].sudo().search_read(
            [('website_published', '=', True)],
            ['name', 'subtitle', 'published_date', 'website_url',
             'autofly_cover_url'],
            order='id desc', limit=3)

    @http.route('/get_testimonial', auth="public", type='jsonrpc')
    def get_testimonial(self):
        """Return the data for testimonial snippet."""
        testimonial = request.env['autofly.testimonial'].sudo().search(
            [], order='id desc', limit=12)
        values = {
            f'slide{i + 1}': [{'id': record.id,
                               'name': record.display_name,
                               'partner_id': record.partner_id.id,
                               'rating': record.rating,
                               'review': record.review,
                               } for record in testimonial[i * 3:(i + 1) * 3]]
            for i in range((len(testimonial) + 2) // 3)
        }
        return values

    @http.route('/autofly/service', type='http', website=True, auth='public',
                methods=['POST'])
    def service_booking(self, **kwargs):
        """Create a service booking from the service page form and redirect
        back to the service page."""
        name = (kwargs.get('name') or '').strip()
        if name:
            request.env['service.booking'].sudo().create({
                'name': name,
                'email': (kwargs.get('email') or '').strip(),
                'description': (kwargs.get('description') or '').strip(),
            })
        return request.redirect('/service')

    @http.route('/cars-search', website=True, type='http', auth='public')
    def car_search(self, **kwargs):
        """Used for searching particular cars."""
        domain = [('website_published', '=', True)]
        # Only add to domain if the value exists and is valid
        car_brand = _to_int((kwargs.get('car-selection') or '').strip())
        if car_brand:
            domain.append(('car_brand_id', '=', car_brand))
        car_type = _to_int((kwargs.get('car-type-selection') or '').strip())
        if car_type:
            domain.append(('car_type_id', '=', car_type))
        car_price = _to_float((kwargs.get('car-price') or '').strip())
        if car_price is not None:
            domain.append(('list_price', '=', car_price))
        car_model = _to_int((kwargs.get('car-model') or '').strip())
        if car_model is not None:
            domain.append(('car_model', '=', str(car_model)))
        car_location = (kwargs.get('car-location') or '').strip()
        if car_location:
            domain.append(('location', 'ilike', car_location))
        result = request.env['product.template'].sudo().search(domain)
        return request.render('theme_autofly.specific_car', {
            'hot_deals': result,
            'res_company': request.env.company.sudo()})

    @http.route('/get_product_tab', auth="public", type='jsonrpc',
                website=True)
    def get_product_tab(self):
        """Controller used to Fetch popular products."""
        hot_deals = request.env['product.template'].sudo().search([
            ('website_published', '=', True),
            ('popular_product', '=', True)])
        res_company = request.env.company
        response = http.Response(
            template='theme_autofly.product_tab_snippet',
            qcontext={
                'hot_deals': hot_deals,
                'res_company': res_company
            }
        )
        return response.render()

    @http.route('/find_car', auth="public", type='jsonrpc', website=True)
    def get_find_car(self):
        """Controller used to fetch car types."""
        hot_deals = request.env['car.types'].sudo().search(
            [], order='id desc', limit=6)
        response = http.Response(template='theme_autofly.find_car_snippet',
                                 qcontext={'hot_deals': hot_deals})
        return response.render()

    @http.route('/get_searched_car', auth="public", type='jsonrpc',
                methods=['POST'])
    def get_search_car(self):
        """Controller used to fetch car brands and car types."""
        brands = request.env['car.brand'].sudo().search([])
        types = request.env['car.types'].sudo().search([])
        return {
            'brand': [{'id': record.id, 'name': record.name}
                      for record in brands],
            'type': [{'id': record.id, 'name': record.name}
                     for record in types],
        }

    @http.route('/get_service_product', auth="public", type='jsonrpc')
    def get_service_product(self):
        """Controller used to fetch service products."""
        return request.env['product.template'].sudo().search_read(
            [('website_published', '=', True), ('type', '=', 'service')],
            fields=['name', 'id', 'description_sale', 'list_price',
                    'website_url'])

    @http.route('/get_garage_car', auth="public", type='jsonrpc')
    def get_garage_car(self):
        """Controller used to fetch garages."""
        car_garages = request.env['car.garage'].sudo().search_read(
            [], fields=['id', 'name'])
        car_types = request.env['car.types'].sudo().search_read(
            [], fields=['id', 'image', 'name'])
        return {'car_garages': car_garages, 'car_types': car_types}
