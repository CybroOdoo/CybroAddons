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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


def format_range(temp_min, temp_max):
    """'2–8 °C' style label of a temperature range."""
    return '%s–%s °C' % ('%g' % temp_min, '%g' % temp_max)


class StockStorageCategory(models.Model):
    """A storage class with a fixed temperature range (a temperature class).

    The range is entered on the Cold Chain section of the storage category
    (pharma_cold_chain module, same field names). A class with a range is a
    temperature class; it is cold chain when its minimum is below 15 °C, the
    rule pharma_cold_chain uses for its own "Is Cold Chain".

    Products are linked to one class (``storage_category_id``, from
    pharmaceutical_base). Customer deliveries are split per class, so one
    sales order gives one delivery per class, whatever the number of lines.
    """
    _inherit = 'stock.storage.category'

    pharma_temp_min = fields.Float(string='Min (°C)', digits=(4, 1))
    pharma_temp_max = fields.Float(string='Max (°C)', digits=(4, 1))
    pharma_cold_chain = fields.Boolean(
        string='Cold Chain', compute='_compute_pharma_cold_chain', store=True,
        help='Set when the class has a range starting below 15 °C. '
             'Deliveries of this class are cold chain: they travel in qualified '
             'cold boxes with a temperature logger, and their vehicle passes the '
             'pre-loading checklist.')
    pharma_range_display = fields.Char(
        string='Temperature Range', compute='_compute_pharma_range_display')

    def _pharma_temp_classes(self):
        """The categories of ``self`` that are temperature classes (have a range)."""
        return self.filtered(lambda c: c.pharma_temp_min or c.pharma_temp_max)

    @api.depends('pharma_temp_min', 'pharma_temp_max')
    def _compute_pharma_cold_chain(self):
        classes = self._pharma_temp_classes()
        for category in self:
            category.pharma_cold_chain = category in classes and category.pharma_temp_min < 15.0

    @api.depends('pharma_temp_min', 'pharma_temp_max')
    def _compute_pharma_range_display(self):
        classes = self._pharma_temp_classes()
        for category in self:
            category.pharma_range_display = format_range(
                category.pharma_temp_min, category.pharma_temp_max) \
                if category in classes else False

    @api.depends('name', 'pharma_temp_min', 'pharma_temp_max')
    @api.depends_context('pharma_show_range')
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get('pharma_show_range'):
            return
        for category in self._pharma_temp_classes():
            category.display_name = '%s (%s)' % (category.name, category.pharma_range_display)

    @api.constrains('pharma_temp_min', 'pharma_temp_max')
    def _check_pharma_temperature_range(self):
        """A valid range, and still inside the range of every product of the class."""
        for category in self._pharma_temp_classes():
            if category.pharma_temp_min >= category.pharma_temp_max:
                raise ValidationError(self.env._(
                    'The minimum temperature of class %s must be below its maximum.',
                    category.name))
        products = self.env['product.template'].with_context(active_test=False).search(
            [('storage_category_id', 'in', self._pharma_temp_classes().ids)])
        products._check_pharma_storage_class()
