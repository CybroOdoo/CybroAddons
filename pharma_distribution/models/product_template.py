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
#############################################################################
"""Product template and variant extensions for storage temperature and licensing."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    """Extend product.template with temperature range storage controls and regulatory license scope."""
    _inherit = 'product.template'

    is_storage = fields.Boolean(
        default=False,
        help='Enable this to configure required storage temperature boundaries for this product.'
    )
    min_temperature = fields.Float(
        string='Minimum Temperature (°C)',
        help='Minimum required storage temperature in Celsius.'
    )
    max_temperature = fields.Float(
        string='Maximum Temperature (°C)',
        help='Maximum required storage temperature in Celsius.'
    )
    license_scope_id = fields.Many2one(
        comodel_name='pharma.license.scope',
        string='Required License Scope',
        tracking=True,
        help='Statutory regulatory license classification required for a customer to purchase this pharmaceutical product.'
    )
    min_shelf_life_days = fields.Integer(
        string='Minimum Shelf-Life for Dispatch (Days)',
        default=0,
        help='Minimum remaining shelf-life in days required for a lot to be reserved or dispatched.'
    )
    storage_condition_display = fields.Char(
        string='Storage Condition',
        compute='_compute_storage_condition_display',
        store=True,
        help='Computed human-readable storage condition from min and max temperature boundaries.'
    )
    storage_category_id = fields.Many2one(
        compute='_compute_storage_category_id',
        store=True,
        readonly=False,
    )

    @api.depends('is_storage', 'min_temperature', 'max_temperature', 'storage_condition_display')
    def _compute_storage_category_id(self):
        """Autofill Storage Class when a category matches the product's storage condition."""
        StorageCategory = self.env['stock.storage.category']
        has_storage_condition = 'storage_condition_display' in StorageCategory._fields
        for rec in self:
            if not rec.is_storage or not rec.storage_condition_display or not has_storage_condition:
                continue
            matched = StorageCategory.search([
                ('storage_condition_display', '=', rec.storage_condition_display),
            ], limit=1)
            if matched:
                rec.storage_category_id = matched

    @api.depends('is_storage', 'min_temperature', 'max_temperature')
    def _compute_storage_condition_display(self):
        """Format minimum and maximum temperature into a readable storage condition string."""
        for rec in self:
            if rec.is_storage:
                min_val = f"{rec.min_temperature:.0f}" if rec.min_temperature.is_integer() else f"{rec.min_temperature:g}"
                max_val = f"{rec.max_temperature:.0f}" if rec.max_temperature.is_integer() else f"{rec.max_temperature:g}"
                rec.storage_condition_display = f"Store {min_val}–{max_val}°C"
            elif getattr(rec, 'storage_conditions', False):
                rec.storage_condition_display = rec.storage_conditions
            else:
                rec.storage_condition_display = False

    @api.constrains('is_storage', 'min_temperature', 'max_temperature')
    def _check_temperature_range(self):
        """Validate that minimum temperature does not exceed maximum temperature when storage is enabled."""
        for rec in self:
            if rec.is_storage and rec.min_temperature > rec.max_temperature:
                raise ValidationError(self.env._(
                    "Minimum Temperature (%(min)s°C) cannot exceed Maximum Temperature (%(max)s°C) for '%(product)s'.",
                    min=rec.min_temperature,
                    max=rec.max_temperature,
                    product=rec.display_name or rec.name
                ))

    @api.constrains('min_shelf_life_days')
    def _check_min_shelf_life_days(self):
        """Ensure minimum shelf-life days is non-negative."""
        for rec in self:
            if rec.min_shelf_life_days < 0:
                raise ValidationError(self.env._(
                    "Minimum Shelf-Life for Dispatch (Days) cannot be negative for '%s'.",
                    rec.display_name or rec.name,
                ))

    def check_partner_license_eligibility(self, partner):
        """Validates whether the customer/partner holds the statutory license scope and permitted category for this product.
        Returns: (is_eligible: bool, error_reason: str)
        """
        self.ensure_one()
        if not partner:
            return True, ""

        customer = partner.pharma_customer_id or self.env['customer'].search([
            ('partner_id', '=', partner.id),
        ], limit=1)

        # 1. Product Category Validation:
        allowed_categories = customer.allowed_product_category_ids if customer else partner.allowed_product_category_ids
        if allowed_categories:
            product_categ = self.categ_id
            matched = False
            curr = product_categ
            while curr:
                if curr in allowed_categories:
                    matched = True
                    break
                curr = curr.parent_id
            if not matched:
                return False, self.env._(
                    "Customer '%(partner)s' does not hold a license for Product Category '%(categ)s' (Permitted Categories: %(allowed)s).",
                    partner=partner.name,
                    categ=product_categ.display_name or product_categ.name,
                    allowed=", ".join(allowed_categories.mapped('name'))
                )

        # 2. License Scope Validation:
        if self.license_scope_id:
            permitted_scopes = customer.license_scope_ids if customer else partner.license_scope_ids
            if permitted_scopes and self.license_scope_id not in permitted_scopes:
                return False, self.env._(
                    "Customer '%(partner)s' does not hold the required license scope '%(scope)s' to purchase '%(prod)s' (Customer's permitted scopes: %(scopes)s).",
                    partner=partner.name,
                    scope=self.license_scope_id.name,
                    prod=self.display_name or self.name,
                    scopes=", ".join(permitted_scopes.mapped('name'))
                )
            if not permitted_scopes:
                return False, self.env._(
                    "Customer '%(partner)s' has no permitted license scopes configured to purchase '%(prod)s' (Requires: '%(scope)s').",
                    partner=partner.name,
                    prod=self.display_name or self.name,
                    scope=self.license_scope_id.name
                )

        return True, ""


class ProductProduct(models.Model):
    """Inherit product.product to expose partner license eligibility checks."""

    _inherit = 'product.product'

    def check_partner_license_eligibility(self, partner):
        """Delegate partner license eligibility validation to the underlying product template."""
        self.ensure_one()
        return self.product_tmpl_id.check_partner_license_eligibility(partner)
