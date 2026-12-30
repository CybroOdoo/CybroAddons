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
from odoo import api, models
from odoo.exceptions import ValidationError

from .stock_storage_category import format_range


class ProductTemplate(models.Model):
    """A product can only be stored in a class whose range fits inside its own."""
    _inherit = 'product.template'

    @api.constrains('storage_category_id', 'is_storage', 'min_temperature', 'max_temperature')
    def _check_pharma_storage_class(self):
        """The whole class range must lie inside the product range: a 2–10 °C
        product can be in Cold 2–8 °C, a 2–5 °C product cannot."""
        for product in self:
            storage_class = product.storage_category_id
            if not (storage_class._pharma_temp_classes() and product.is_storage):
                continue
            if storage_class.pharma_temp_min < product.min_temperature \
                    or storage_class.pharma_temp_max > product.max_temperature:
                raise ValidationError(self.env._(
                    '%(product)s must be kept at %(own)s, but class %(cls)s allows '
                    '%(range)s. Choose a class whose range lies inside the product '
                    'range, or create one for it.',
                    product=product.display_name,
                    own=format_range(product.min_temperature, product.max_temperature),
                    cls=storage_class.name, range=storage_class.pharma_range_display))

    def _pharma_temperature_range(self):
        """(min, max) the product must be kept in: its own range, else the range
        of its temperature class, else None."""
        self.ensure_one()
        if self.is_storage:
            return self.min_temperature, self.max_temperature
        storage_class = self.storage_category_id
        if storage_class._pharma_temp_classes():
            return storage_class.pharma_temp_min, storage_class.pharma_temp_max
        return None
