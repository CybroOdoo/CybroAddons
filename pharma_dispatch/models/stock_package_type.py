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
from odoo import fields, models


class StockPackageType(models.Model):
    """Mark the package types that are qualified cold boxes."""
    _inherit = 'stock.package.type'

    is_cold_box = fields.Boolean(
        string='Cold Box',
        help='Packages of this type are qualified cold boxes (insulated '
             'shippers). The cold-chain goods packed in them show as the '
             'cold boxes of their shipment.',
    )
    qualified_class_ids = fields.Many2many(
        comodel_name='stock.storage.category', relation='stock_package_type_qualified_class_rel',
        column1='package_type_id', column2='storage_class_id',
        string='Qualified for Classes',
        domain="['|', ('pharma_temp_min', '!=', 0), ('pharma_temp_max', '!=', 0)]",
        help='Temperature classes this cold box is qualified for. A cold-chain '
             'delivery can only travel in cold boxes qualified for its class.')
