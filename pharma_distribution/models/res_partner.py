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
"""Partner extensions for pharmaceutical approval status and license scopes."""
from odoo import api, fields, models
from odoo.exceptions import AccessError


class ResPartner(models.Model):
    """Extend res.partner with pharmaceutical approval flag and customer link."""
    _inherit = 'res.partner'

    is_pharma_approved_customer = fields.Boolean(
        string='Approved Pharma Customer',
        compute='_compute_is_pharma_approved_customer',
        store=True,
        copy=False,
        index=True,
        readonly=True,
        tracking=True,
        help='Indicates whether this partner is an approved customer in Customer Registration and License Management.'
    )
    pharma_customer_id = fields.Many2one(
        comodel_name='customer',
        string='Pharma Customer Registration',
        copy=False,
        help='Linked record in customer registration model.'
    )
    pharma_customer_type = fields.Selection(
        related='pharma_customer_id.customer_type',
        string='Pharma Customer Type',
        readonly=True,
    )
    pharma_customer_state = fields.Selection(
        related='pharma_customer_id.state',
        string='Pharma Customer Status',
        readonly=True,
    )
    is_license_expired = fields.Boolean(
        related='pharma_customer_id.is_license_expired',
        string='Pharma License Expired',
        readonly=True,
    )
    is_license_expiring_soon = fields.Boolean(
        related='pharma_customer_id.is_license_expiring_soon',
        string='Pharma License Expiring Soon',
        readonly=True,
    )
    expired_license_info = fields.Char(
        related='pharma_customer_id.expired_license_info',
        string='Expired License Details',
        readonly=True,
    )
    expiring_soon_license_info = fields.Char(
        related='pharma_customer_id.expiring_soon_license_info',
        string='Expiring Soon License Details',
        readonly=True,
    )
    license_scope_ids = fields.Many2many(
        comodel_name='pharma.license.scope',
        relation='res_partner_pharma_license_scope_rel',
        column1='partner_id',
        column2='scope_id',
        string='Permitted License Scopes',
        readonly=True,
        help='Statutory regulatory medicine scopes this customer is licensed to purchase.'
    )
    allowed_product_category_ids = fields.Many2many(
        comodel_name='product.category',
        relation='res_partner_product_category_rel',
        column1='partner_id',
        column2='category_id',
        string='Permitted Product Categories',
        readonly=True,
        help='Product categories this customer is licensed to buy. If specified, only products within these categories (or subcategories) can be sold.'
    )
    pharma_customer_ids = fields.One2many(
        comodel_name='customer',
        inverse_name='partner_id',
        string='Pharma Registrations & Renewals',
        help='All customer registration and renewal qualification records linked to this partner.'
    )
    pharma_customer_count = fields.Integer(
        string='Pharma Record Count',
        compute='_compute_pharma_customer_count',
    )

    @api.depends('pharma_customer_id', 'pharma_customer_id.state', 'pharma_customer_id.is_blocked')
    def _compute_is_pharma_approved_customer(self):
        for partner in self:
            customer = partner.pharma_customer_id
            partner.is_pharma_approved_customer = bool(
                customer and customer.state == 'approved' and not customer.is_blocked
            )

    @api.model_create_multi
    def create(self, vals_list):
        """Prevent non-superuser creation of the system-managed pharma approval flag."""
        if not self.env.su:
            for vals in vals_list:
                if 'is_pharma_approved_customer' in vals:
                    raise AccessError(self.env._(
                        "The 'Approved Pharma Customer' flag is system-managed and cannot be set directly."
                    ))
        return super().create(vals_list)

    def write(self, vals):
        """Prevent non-superuser modification of the system-managed pharma approval flag."""
        if not self.env.su and 'is_pharma_approved_customer' in vals:
            raise AccessError(self.env._(
                "The 'Approved Pharma Customer' flag is system-managed and cannot be modified directly."
            ))
        return super().write(vals)

    @api.depends('pharma_customer_ids', 'pharma_customer_id')
    def _compute_pharma_customer_count(self):
        Customer = self.env['customer'].with_context(active_test=False)
        for partner in self:
            records = Customer.search([('partner_id', '=', partner.id)])
            if partner.pharma_customer_id:
                records |= partner.pharma_customer_id
            partner.pharma_customer_count = len(records)

    def action_view_pharma_customer(self):
        """Action button on partner form to navigate to customer registration and renewal records."""
        self.ensure_one()
        records = self.env['customer'].with_context(active_test=False).search([('partner_id', '=', self.id)])
        if self.pharma_customer_id:
            records |= self.pharma_customer_id
        if not records:
            return False

        if len(records) == 1:
            return {
                'name': self.env._('Pharma Customer Qualification'),
                'type': 'ir.actions.act_window',
                'res_model': 'customer',
                'res_id': records.id,
                'view_mode': 'form',
                'context': {'active_test': False},
                'target': 'current',
            }

        return {
            'name': self.env._('Pharma Registrations & Renewals'),
            'type': 'ir.actions.act_window',
            'res_model': 'customer',
            'domain': [('id', 'in', records.ids)],
            'view_mode': 'list,form',
            'context': {'default_partner_id': self.id, 'active_test': False},
            'target': 'current',
        }
