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
from odoo import api, fields, models


class StockLocation(models.Model):
    _inherit = 'stock.location'

    is_dispose_location = fields.Boolean(
        string='Is Disposal Location',
        default=False,
        copy=False,
        help='Technical flag identifying dedicated warehouse disposal locations.',
    )


class StockWarehouse(models.Model):
    """Extend stock.warehouse with disposal location for expired pharmaceutical products."""
    _inherit = 'stock.warehouse'

    dispose_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Disposal Location',
        domain="['|', ('usage', '=', 'internal'), ('usage', '=', 'inventory')]",
        check_company=True,
        help='Location in the warehouse where expired products are moved for disposal.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Pre-create and map the Disposal location whenever a new warehouse is created."""
        warehouses = super().create(vals_list)
        for wh in warehouses:
            if not wh.dispose_location_id:
                wh._get_or_create_dispose_location()
        return warehouses

    @api.model
    def _init_dispose_locations(self):
        """Ensure all existing warehouses have a pre-created Disposal location."""
        warehouses = self.with_context(active_test=False).search([
            ('dispose_location_id', '=', False),
        ])
        for wh in warehouses:
            wh._get_or_create_dispose_location()

    def _get_or_create_dispose_location(self):
        """Return the warehouse disposal location, creating it if it doesn't exist."""
        self.ensure_one()
        if self.dispose_location_id:
            return self.dispose_location_id

        # Search for an existing flagged disposal location associated with this warehouse
        dispose_loc = self.env['stock.location'].search([
            ('warehouse_id', '=', self.id),
            ('usage', '=', 'internal'),
            ('is_dispose_location', '=', True),
        ], limit=1)

        if not dispose_loc:
            # Create a dedicated Disposal location under the warehouse view location
            parent_loc = self.view_location_id or self.lot_stock_id.location_id
            dispose_loc = self.env['stock.location'].create({
                'name': self.env._('Disposal'),
                'usage': 'internal',
                'is_dispose_location': True,
                'location_id': parent_loc.id if parent_loc else self.lot_stock_id.id,
                'company_id': self.company_id.id,
                'warehouse_id': self.id,
            })

        self.dispose_location_id = dispose_loc.id
        return dispose_loc

