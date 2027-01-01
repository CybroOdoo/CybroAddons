# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from collections import defaultdict

from odoo import api, models

from .livestock_trade import LIVESTOCK

PRODUCT_LIMIT = 15
OUT_OF_STOCK_LIMIT = 10


class AgricultureInventoryDashboard(models.AbstractModel):
    """#68 Farm products on hand. Values are for farm managers only."""
    _name = 'agriculture.inventory.dashboard'
    _inherit = ['agriculture.dashboard.mixin']
    _description = 'Inventory Dashboard'

    @api.readonly
    @api.model
    def get_data(self, farm_id=False):
        scope = self._get_scope(farm_id=farm_id)
        farms, selected = scope['all_farms'], scope['farms']
        is_manager = self.env.user.has_group('agriculture_basic.group_agri_manager')
        # a manager who looks at every farm also sees what lies in the other warehouses of the company
        every_warehouse = is_manager and not scope['farm']
        stock = self._read_stock(selected, every_warehouse)
        quantities, values = defaultdict(float), defaultdict(float)
        for product, _location, quantity, value in stock:
            quantities[product] += quantity
            values[product] += value
        in_stock = [product for product in quantities if product.uom_id.compare(quantities[product], 0.0) > 0]
        negative = [product for product in quantities if product.uom_id.compare(quantities[product], 0.0) < 0]
        listed = sorted(in_stock + negative, key=lambda product: (
            quantities[product] >= 0, -values[product] if is_manager else 0, product.display_name))
        return {
            **self._get_filter_data(scope),
            'show_value': is_manager,
            'product_count': len(in_stock),
            'negative_count': len(negative),
            'value': sum(values.values()) if is_manager else 0.0,
            'products': {
                'count': len(listed),
                'lines': [{
                    'id': product.id,
                    'name': product.display_name,
                    'type': self._get_type_labels()[product.agri_type],
                    'quantity': quantities[product],
                    'uom': product.uom_id.name,
                    'value': values[product] if is_manager else 0.0,
                } for product in listed[:PRODUCT_LIMIT]],
            },
            'types': self._get_types(in_stock, values, is_manager),
            'places': self._get_places(stock, farms, is_manager),
            'out_of_stock': self._get_out_of_stock(in_stock + negative),
        }

    def _get_type_labels(self):
        return dict(self.env['product.template']._fields['agri_type']._description_selection(self.env))

    def _read_stock(self, farms, every_warehouse):
        """[(product, location, quantity, value)] of the farm products on hand."""
        domain = [
            ('company_id', '=', self.env.company.id),
            ('location_id.usage', '=', 'internal'),
            ('product_id.agri_type', '!=', False),
        ]
        if not every_warehouse:
            domain.append(('location_id', 'child_of', farms.sudo().warehouse_id.view_location_id.ids))
        # sudo: farm users have no inventory rights, the locations are limited to their own farms
        return self.env['stock.quant'].sudo()._read_group(
            domain, ['product_id', 'location_id'], ['quantity:sum', 'value:sum'])

    def _get_types(self, products, values, is_manager):
        rows = []
        for key, label in self._get_type_labels().items():
            of_type = [product for product in products if product.agri_type == key]
            if of_type:
                rows.append({
                    'key': key,
                    'label': label,
                    'count': len(of_type),
                    'value': sum(values[product] for product in of_type) if is_manager else 0.0,
                })
        return rows

    def _get_places(self, stock, farms, is_manager):
        """Stock per farm; what is not in a farm warehouse is shown under its own warehouse."""
        farm_by_warehouse = {farm.warehouse_id.id: farm.name for farm in farms.sudo()}
        places = {}
        for product, location, quantity, value in stock:
            warehouse = location.warehouse_id
            place = places.setdefault(warehouse.id, {
                'key': warehouse.id,
                'label': farm_by_warehouse.get(warehouse.id) or warehouse.name or self.env._("Other locations"),
                'quantities': defaultdict(float),
                'value': 0.0,
            })
            place['quantities'][product] += quantity
            place['value'] += value
        return sorted([{
            'key': place['key'],
            'label': place['label'],
            'count': sum(product.uom_id.compare(quantity, 0.0) > 0
                         for product, quantity in place['quantities'].items()),
            'value': place['value'] if is_manager else 0.0,
        } for place in places.values()], key=lambda place: place['label'])

    def _get_out_of_stock(self, listed):
        """Farm products that are followed in stock with nothing on hand. Animals live in their batch, not here."""
        products = self.env['product.product'].search([
            ('agri_type', 'not in', [False, LIVESTOCK]),
            ('is_storable', '=', True),
            ('company_id', 'in', [False, self.env.company.id]),
            ('id', 'not in', [product.id for product in listed]),
        ], order='name, id')
        labels = self._get_type_labels()
        return {
            'count': len(products),
            'lines': [{'id': product.id, 'name': product.display_name, 'type': labels[product.agri_type]}
                      for product in products[:OUT_OF_STOCK_LIMIT]],
        }
