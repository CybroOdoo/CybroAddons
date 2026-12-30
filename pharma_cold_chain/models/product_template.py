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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    """Adds product-specific temperature limits and cold chain flag."""
    _inherit = 'product.template'

    pharma_temp_min = fields.Float(
        string='Min Temp (°C)',
        digits=(5, 2),
        help='Product-specific minimum storage temperature.',
    )
    pharma_temp_max = fields.Float(
        string='Max Temp (°C)',
        digits=(5, 2),
        help='Product-specific maximum storage temperature.',
    )
    pharma_alert_min = fields.Float(
        string='Alert Min (°C)',
        digits=(5, 2),
        help='Product-specific lower alert threshold.',
    )
    pharma_alert_max = fields.Float(
        string='Alert Max (°C)',
        digits=(5, 2),
        help='Product-specific upper alert threshold.',
    )
    pharma_excursion_minutes = fields.Integer(
        string='Tolerance Duration (Mins)',
        default=15,
        help='Product-specific allowed minutes outside permitted range before excursion is declared.',
    )
    pharma_excursion_budget_minutes = fields.Integer(
        string='Total Lifetime Excursion Budget (Mins)',
        default=120,
        help='Maximum cumulative minutes outside permitted temperature range allowed across this product lifetime before permanent rejection.',
    )
    pharma_max_time_out_of_refrigeration = fields.Integer(
        string='Max Dock Time Out of Refrigeration (Mins)',
        default=30,
        help='Maximum allowable exposure time (minutes) at ambient conditions on the packing dock between retrieval from cold storage and loading into the transport vehicle.',
    )
    pharma_cold_chain = fields.Boolean(
        string='Cold Chain Required',
        compute='_compute_pharma_cold_chain',
        store=True,
        help='True when this product requires temperature-controlled handling.',
    )
   

    @api.depends(
        'pharma_temp_min', 'pharma_temp_max',
        'storage_category_id', 'storage_category_id.pharma_is_cold_chain'
    )
    def _compute_pharma_cold_chain(self):
        for rec in self:
            if rec.pharma_temp_min or rec.pharma_temp_max:
                rec.pharma_cold_chain = True
            else:
                rec.pharma_cold_chain = bool(rec.storage_category_id and rec.storage_category_id.pharma_is_cold_chain)

    @api.constrains(
        'pharma_temp_min', 'pharma_temp_max',
        'pharma_alert_min', 'pharma_alert_max', 'pharma_excursion_minutes'
    )
    def _check_product_temp_limits(self):
        for rec in self:
            if rec.pharma_temp_min or rec.pharma_temp_max:
                if rec.pharma_temp_min > rec.pharma_temp_max:
                    raise ValidationError(self.env._(
                        "Product '%(product)s': Minimum temperature (%(min)s°C) cannot exceed maximum temperature (%(max)s°C).",
                        product=rec.name, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_alert_min and (rec.pharma_alert_min < rec.pharma_temp_min or rec.pharma_alert_min > rec.pharma_temp_max):
                    raise ValidationError(self.env._(
                        "Product '%(product)s': Alert Min (%(alert)s°C) must be within [%(min)s°C - %(max)s°C].",
                        product=rec.name, alert=rec.pharma_alert_min, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_alert_max and (rec.pharma_alert_max < rec.pharma_temp_min or rec.pharma_alert_max > rec.pharma_temp_max):
                    raise ValidationError(self.env._(
                        "Product '%(product)s': Alert Max (%(alert)s°C) must be within [%(min)s°C - %(max)s°C].",
                        product=rec.name, alert=rec.pharma_alert_max, min=rec.pharma_temp_min, max=rec.pharma_temp_max))
                if rec.pharma_excursion_minutes < 0:
                    raise ValidationError(self.env._(
                        "Product '%(product)s': Tolerance duration cannot be negative.", product=rec.name))

    def _pharma_temp_limits(self):
        """Returns the effective temperature limits dict for this product."""
        self.ensure_one()
        if self.pharma_temp_min or self.pharma_temp_max:
            tol = self.pharma_excursion_minutes
            return {
                'has_temp_limits': True,
                'is_cold_chain': True,
                'temp_min': self.pharma_temp_min,
                'temp_max': self.pharma_temp_max,
                'alert_min': self.pharma_alert_min,
                'alert_max': self.pharma_alert_max,
                'excursion_minutes': tol if (tol is not False and tol is not None) else 15,
                'excursion_budget_minutes': self.pharma_excursion_budget_minutes or 120,
            }
        storage_cat = self.storage_category_id
        if storage_cat and (storage_cat.pharma_is_cold_chain or storage_cat.pharma_temp_min or storage_cat.pharma_temp_max):
            tol = storage_cat.pharma_excursion_minutes
            return {
                'has_temp_limits': True,
                'is_cold_chain': bool(storage_cat.pharma_is_cold_chain),
                'temp_min': storage_cat.pharma_temp_min,
                'temp_max': storage_cat.pharma_temp_max,
                'alert_min': storage_cat.pharma_alert_min,
                'alert_max': storage_cat.pharma_alert_max,
                'excursion_minutes': tol if (tol is not False and tol is not None) else 15,
                'excursion_budget_minutes': self.pharma_excursion_budget_minutes or 120,
            }
        return {
            'has_temp_limits': False,
            'is_cold_chain': False,
            'temp_min': False,
            'temp_max': False,
            'alert_min': False,
            'alert_max': False,
            'excursion_minutes': 0,
            'excursion_budget_minutes': self.pharma_excursion_budget_minutes or 120,
        }


class ProductProduct(models.Model):
    """Delegates temperature limits retrieval to template."""
    _inherit = 'product.product'

    def _pharma_temp_limits(self):
        self.ensure_one()
        return self.product_tmpl_id._pharma_temp_limits()

