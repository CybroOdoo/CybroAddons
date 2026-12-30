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
from odoo import api, models


class StockStorageCategory(models.Model):
    """Ensure default distribution storage categories receive temperature bounds when cold chain is installed."""
    _inherit = 'stock.storage.category'

    @api.model
    def _apply_default_pharma_temp_ranges(self):
        """Populate cold-chain temperature ranges on default storage categories when available."""
        if 'pharma_temp_min' not in self._fields or 'pharma_temp_max' not in self._fields:
            return
        defaults = {
            'pharma_distribution.storage_category_ambient': (15.0, 25.0),
            'pharma_distribution.storage_category_controlled_cool': (8.0, 15.0),
            'pharma_distribution.storage_category_cold': (2.0, 8.0),
            'pharma_distribution.storage_category_frozen': (-25.0, -15.0),
        }
        for xmlid, (temp_min, temp_max) in defaults.items():
            category = self.env.ref(xmlid, raise_if_not_found=False)
            if category and not category.pharma_temp_min and not category.pharma_temp_max:
                category.write({
                    'pharma_temp_min': temp_min,
                    'pharma_temp_max': temp_max,
                })
