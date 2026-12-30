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
"""Sale order and order line extensions for pharmaceutical license enforcement."""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import plaintext2html
from odoo.tools.misc import formatLang


class SaleOrder(models.Model):
    """Enforce approved customer qualification and license validity on Sale Orders."""
    _inherit = 'sale.order'

    approved_customer_ids = fields.Many2many(
        comodel_name='res.partner',
        compute='_compute_approved_customer_ids',
        string='Approved Customers',
        help='Technical field computing approved pharmaceutical customers for the customer dropdown domain.',
    )

    is_customer_license_expired = fields.Boolean(
        compute='_compute_customer_license_alerts',
        string='Customer License Expired',
        help='Indicates whether the selected customer has any expired regulatory license.',
    )
    is_customer_license_expiring_soon = fields.Boolean(
        compute='_compute_customer_license_alerts',
        string='Customer License Expiring Soon',
        help='Indicates whether the selected customer has any license expiring within 2 days.',
    )
    customer_expired_license_info = fields.Char(
        compute='_compute_customer_license_alerts',
    )
    pharma_expired_license_action = fields.Selection(
        related='company_id.pharma_expired_license_action',
        string='Expired License Action',
    )
    customer_expiring_soon_license_info = fields.Char(
        compute='_compute_customer_license_alerts',
    )
    coa_count = fields.Integer(
        compute='_compute_delivery_coa_count',
        string='CoA Count',
        help='Count of Certificate of Analysis reports for batches across deliveries of this order.',
    )

    @api.depends('picking_ids.move_line_ids.lot_id', 'picking_ids.move_ids.lot_ids')
    def _compute_delivery_coa_count(self):
        for order in self:
            lots = self.env['stock.lot']
            for picking in order.picking_ids:
                lots |= picking._get_delivery_lots()
            order.coa_count = len(lots)

    def action_view_delivery_coas(self):
        """Open the list of separate CoA reports for all batches on deliveries of this sale order."""
        self.ensure_one()
        pickings = self.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing') or self.picking_ids
        if not pickings:
            raise UserError(self.env._("No delivery orders exist for this sale order yet."))
        lots = self.env['stock.lot']
        for p in pickings:
            lots |= p._get_delivery_lots()
        if not lots:
            raise UserError(self.env._(
                "No batches/lots have been allocated to the delivery order(s) yet.\n\n"
                "Please assign lots in the Delivery Order's Detailed Operations."
            ))
        coa_ids = []
        for lot in lots:
            coa = pickings[0]._get_or_create_lot_coa(lot)
            if coa:
                coa_ids.append(coa.id)

        action = {
            'name': self.env._(
                'Certificates of Analysis — %(order)s (%(count)d Batches)',
                order=self.name,
                count=len(coa_ids),
            ),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.coa',
            'view_mode': 'list,form',
            'views': [
                (self.env.ref('pharma_distribution.view_pharma_coa_delivery_list').id, 'list'),
                (self.env.ref('pharma_traceability_coa.view_pharma_coa_form').id, 'form'),
            ],
            'domain': [('id', 'in', coa_ids)],
            'context': {
                'default_sale_id': self.id,
            },
        }
        return action

    @api.depends('partner_id', 'partner_id.pharma_customer_id',
                 'partner_id.pharma_customer_id.is_license_expired',
                 'partner_id.pharma_customer_id.is_license_expiring_soon')
    def _compute_customer_license_alerts(self):
        for order in self:
            partner = order.partner_id
            customer = partner.pharma_customer_id if partner else False
            if not customer and partner:
                customer = self.env['customer'].search([
                    ('partner_id', '=', partner.id),
                    ('state', '=', 'approved'),
                ], limit=1)

            if customer:
                order.is_customer_license_expired = customer.is_license_expired
                order.is_customer_license_expiring_soon = customer.is_license_expiring_soon
                order.customer_expired_license_info = customer.expired_license_info
                order.customer_expiring_soon_license_info = customer.expiring_soon_license_info
            else:
                order.is_customer_license_expired = False
                order.is_customer_license_expiring_soon = False
                order.customer_expired_license_info = False
                order.customer_expiring_soon_license_info = False

    @api.depends('company_id')
    def _compute_approved_customer_ids(self):
        """Restricts customer selection strictly to approved, non-blocked pharmaceutical customers."""
        # Find all approved, non-blocked customers (including those with expired licenses so they can be selected in quotation)
        valid_customers = self.env['customer'].search([
            ('state', '=', 'approved'),
            ('is_blocked', '=', False),
        ])
        approved_partners = valid_customers.mapped('partner_id')

        # Also include any partner explicitly flagged approved, excluding blocked customers
        flagged_partners = self.env['res.partner'].search([
            ('is_pharma_approved_customer', '=', True),
        ])
        blocked_partners = self.env['customer'].search([
            ('is_blocked', '=', True),
        ]).mapped('partner_id')
        total_partners = (approved_partners | flagged_partners) - blocked_partners
        for order in self:
            order.approved_customer_ids = total_partners

    @api.onchange('partner_id')
    def _onchange_partner_id_check_pharma_license(self):
        """No modal popup warning on customer selection; the inline form-level banner is used."""
        return {}

    @api.constrains('partner_id', 'partner_shipping_id')
    def _check_approved_and_valid_customer(self):
        """Validates that any selected customer on a sale order has completed approval and licensed shipping address."""
        Customer = self.env['customer']
        for order in self:
            if not order.partner_id:
                continue

            customer = order.partner_id.pharma_customer_id or Customer.search([
                ('partner_id', '=', order.partner_id.id),
            ], limit=1)

            if customer and customer.is_blocked:
                raise ValidationError(self.env._(
                    "Customer '%s' is currently BLOCKED in Customer Registration & License Management "
                    "and cannot be selected on Sale Orders.",
                    order.partner_id.name
                ))

            # Check 1: Approval validation
            is_approved = (
                order.partner_id.is_pharma_approved_customer
                or (customer and customer.state == 'approved')
            )
            if not is_approved:
                raise ValidationError(self.env._(
                    "Customer '%s' has not been approved in Customer Registration & License Management. "
                    "Only approved pharmaceutical customers can be selected on Sale Orders.",
                    order.partner_id.name
                ))

            # Check 2: Shipping address must match the customer's licensed address
            if order.partner_shipping_id and customer:
                Customer._validate_shipping_address_matches_license(
                    order.partner_id,
                    customer,
                    order.partner_shipping_id,
                    action_label=self.env._('Sale Order'),
                )

    @api.constrains('order_line', 'partner_id')
    def _check_all_order_lines_pharma_compliance(self):
        """Validate all order lines against the selected partner's license scope and allowed categories."""
        for order in self:
            if not order.partner_id:
                continue
            for line in order.order_line.filtered(lambda ln: not ln.display_type and ln.product_id):
                is_eligible, reason = line.product_id.check_partner_license_eligibility(order.partner_id)
                if not is_eligible:
                    raise ValidationError(self.env._(
                        "Sale Order creation/saving is BLOCKED:\n\n"
                        "Customer '%(partner)s' does not hold a valid license to purchase '%(product)s':\n"
                        "%(reason)s",
                        partner=order.partner_id.name,
                        product=line.product_id.display_name,
                        reason=reason
                    ))

    def action_confirm(self):
        """Strict pharmaceutical compliance verification before confirming a sale order:
        1. Customer qualification & approval verification.
        2. License validity & expiry check (blocks if expired).
        3. Product category and license-scope validation on every ordered product.
        Blocks confirmation and raises ValidationError if any check fails.
        """
        for order in self:
            order._validate_pharma_order_confirmation()
        return super().action_confirm()

    def _validate_pharma_order_confirmation(self):
        """Performs comprehensive regulatory checks prior to quotation confirmation into a sale order."""
        self.ensure_one()
        partner = self.partner_id
        if not partner:
            raise ValidationError(self.env._("Cannot confirm Sale Order without a customer."))

        customer = partner.pharma_customer_id or self.env['customer'].search([
            ('partner_id', '=', partner.id),
        ], limit=1)

        # 1. Approval, block status, license expiry, and licensed shipping address checks
        expired_warning = self.env['customer']._validate_partner_commercial_eligibility(
            partner,
            customer=customer,
            shipping_partner=self.partner_shipping_id,
            action_label=self.env._('Sale Order confirmation'),
            company=self.company_id,
        )
        if expired_warning:
            self.message_post(body=plaintext2html(expired_warning))

        # 3. Product category & license-scope validation for each order line
        compliance_errors = []
        disposal_errors = []
        for line in self.order_line.filtered(lambda ln: not ln.display_type and ln.product_id):
            is_eligible, reason = line.product_id.check_partner_license_eligibility(partner)
            if not is_eligible:
                compliance_errors.append(f"• Product '{line.product_id.display_name}': {reason}")
            if line.lot_id and line._is_lot_in_disposal_location(line.lot_id):
                disposal_errors.append(
                    f"• Lot/Batch '{line.lot_id.name}' (Product '{line.product_id.display_name}') is located in a disposal location."
                )

        if disposal_errors:
            raise ValidationError(self.env._(
                "Sale Order confirmation is BLOCKED - Lot in Disposal Location:\n\n"
                "%(errors)s\n\n"
                "Lots in a disposal location cannot be sold.",
                errors="\n".join(disposal_errors)
            ))

        if compliance_errors:
            raise ValidationError(self.env._(
                "Sale Order confirmation is BLOCKED - License Scope & Product Category Mismatch:\n\n"
                "Customer '%(partner)s' does not have statutory license clearance for the following products on this order:\n\n"
                "%(errors)s\n\n"
                "Please remove the unapproved products from the order or update the customer's statutory license qualifications before confirmation.",
                partner=partner.name,
                errors="\n".join(compliance_errors)
            ))

        # 4. Customer Credit Limit Verification
        commercial_partner = partner.commercial_partner_id
        credit_limit = commercial_partner.credit_limit
        if credit_limit > 0:
            current_order_amount = self.amount_total / (self.currency_rate or 1.0)
            total_credit = (
                commercial_partner.credit
                + commercial_partner.credit_to_invoice
                + current_order_amount
            )
            if total_credit > credit_limit:
                limit_str = formatLang(self.env, credit_limit, currency_obj=self.company_id.currency_id)
                total_str = formatLang(self.env, total_credit, currency_obj=self.company_id.currency_id)
                excess_str = formatLang(self.env, total_credit - credit_limit, currency_obj=self.company_id.currency_id)
                current_str = formatLang(self.env, current_order_amount, currency_obj=self.company_id.currency_id)
                due_str = formatLang(self.env, commercial_partner.credit, currency_obj=self.company_id.currency_id)
                uninv_str = formatLang(self.env, commercial_partner.credit_to_invoice, currency_obj=self.company_id.currency_id)
                raise ValidationError(self.env._(
                    "Sale Order confirmation is BLOCKED - Customer Credit Limit Exceeded:\n\n"
                    "Customer '%(partner)s' has exceeded their approved credit limit by %(excess)s.\n\n"
                    "• Partner Credit Limit: %(limit)s\n"
                    "• Total Credit Exposure: %(total)s\n"
                    "  - Outstanding Unpaid Invoices: %(due)s\n"
                    "  - Confirmed Orders Pending Invoicing: %(uninv)s\n"
                    "  - Current Quotation: %(current)s\n\n"
                    "Please clear outstanding invoices or adjust the credit limit in the customer's Accounting tab before confirming this order.",
                    partner=commercial_partner.name,
                    excess=excess_str,
                    limit=limit_str,
                    total=total_str,
                    due=due_str,
                    uninv=uninv_str,
                    current=current_str,
                ))


class SaleOrderLine(models.Model):
    """Enforce license-scope, product category compliance, and lot disposal checks on Sale Order lines."""
    _inherit = 'sale.order.line'

    lot_id = fields.Many2one(
        comodel_name='stock.lot',
        string='Lot / Batch',
        domain="[('product_id', '=', product_id)]",
        copy=False,
        help='Optional lot/batch number selected for this sale order line.',
    )

    def _is_lot_in_disposal_location(self, lot):
        """Return True if the given lot has stock in any warehouse disposal location."""
        if not lot:
            return False
        company = self.company_id or self.env.company
        warehouses = self.env['stock.warehouse'].sudo().search([
            ('dispose_location_id', '!=', False),
            ('company_id', '=', company.id),
        ])
        dispose_locations = warehouses.mapped('dispose_location_id')
        if not dispose_locations:
            return False
        return bool(self.env['stock.quant'].sudo().search_count([
            ('lot_id', '=', lot.id),
            ('location_id', 'in', dispose_locations.ids),
            ('quantity', '>', 0),
        ], limit=1))

    @api.onchange('product_id')
    def _onchange_product_id_check_pharma_license(self):
        """Warn user immediately when selecting a product for which customer has no license/scope/category."""
        if self.lot_id and self.lot_id.product_id != self.product_id:
            self.lot_id = False
        if not self.product_id or not self.order_id.partner_id:
            return {}

        is_eligible, reason = self.product_id.check_partner_license_eligibility(self.order_id.partner_id)
        if not is_eligible:
            return {
                'warning': {
                    'title': self.env._("Customer Has No License For This Product!"),
                    'message': self.env._(
                        "Attention: Customer '%(partner)s' does not have statutory license clearance for '%(product)s':\n\n"
                        "%(reason)s\n\n"
                        "Commercial sale of this product to this customer is restricted by pharmaceutical compliance.",
                        partner=self.order_id.partner_id.name,
                        product=self.product_id.display_name,
                        reason=reason
                    )
                }
            }
        return {}

    @api.constrains('product_id', 'order_id')
    def _check_product_pharma_license_scope(self):
        """Block saving/creating sale order lines with products outside customer's license scope or permitted categories."""
        for line in self:
            if line.display_type or not line.product_id or not line.order_id.partner_id:
                continue
            is_eligible, reason = line.product_id.check_partner_license_eligibility(line.order_id.partner_id)
            if not is_eligible:
                raise ValidationError(self.env._(
                    "Sale Order creation/saving is BLOCKED:\n\n"
                    "Customer '%(partner)s' does not hold a valid license to purchase '%(product)s':\n"
                    "%(reason)s",
                    partner=line.order_id.partner_id.name,
                    product=line.product_id.display_name,
                    reason=reason
                ))

    @api.constrains('lot_id', 'order_id')
    def _check_lot_not_in_disposal_location(self):
        """Block creating or saving sale order lines with a lot located in a disposal location."""
        for line in self:
            if line.display_type or not line.lot_id:
                continue
            if line._is_lot_in_disposal_location(line.lot_id):
                raise ValidationError(self.env._(
                    "Sale Order creation/saving is BLOCKED:\n\n"
                    "Lot/Batch '%(lot)s' is currently in a disposal location and cannot be sold.",
                    lot=line.lot_id.name,
                ))
