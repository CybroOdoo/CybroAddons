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
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """ This is to add new fields to the settings.res.config.settings is
    inherited."""
    _inherit = 'res.config.settings'

    show_product_image_in_sale_report = fields.Boolean(
        string="Show Product Image", default=False,
        help="Enable Show Product Image")
    sale_document_approve = fields.Boolean(
        config_parameter='all_in_one_sales_kit.sale_document_approve',
        string="Sale Document Approval",
        help="Sale Approval")
    product_restriction = fields.Boolean(
        string='Out Of Stock Product Restriction',
        help='Enable Out Of Stock Product Restriction')
    check_stock = fields.Selection(
        [('on_hand_quantity', 'On Hand Quantity'),
         ('forecast_quantity', 'Forecast Quantity')], string="Based On",
        help='Choose the type of restriction')
    automate_invoice = fields.Boolean(
        string='Create Invoice', default=False,
        help="Create invoices for sales order")
    automate_validate_invoice = fields.Boolean(
        string='Validate Invoice', default=False,
        help="Automate validation of invoice")
    automate_print_invoices = fields.Boolean(
        string='Print Invoices', default=False,
        help="Print invoice from corresponding sales order")

    @api.model
    def set_values(self):
        """The function set_values() is to store the new fields values."""
        self.env['ir.config_parameter'].sudo().set_bool(
            'sale_product_image.show_product_image_in_sale_report',
            self.show_product_image_in_sale_report)
        self.env['ir.config_parameter'].sudo().set_bool(
            'sale_stock_restrict.product_restriction',
            self.product_restriction)
        self.env['ir.config_parameter'].sudo().set_str(
            'sale_stock_restrict.check_stock',
            self.check_stock or False)
        self.env['ir.config_parameter'].sudo().set_bool(
            'automate_print_invoices', self.automate_print_invoices)
        self.env['ir.config_parameter'].sudo().set_bool(
            'automate_invoice', self.automate_invoice)
        self.env['ir.config_parameter'].sudo().set_bool(
            'automate_validate_invoice', self.automate_validate_invoice)
        res = super().set_values()
        return res

    def get_values(self):
        """Show the new field values."""
        res = super().get_values()
        ICP = self.env['ir.config_parameter'].sudo()
        res.update(
            show_product_image_in_sale_report=ICP.get_bool(
                'sale_product_image.show_product_image_in_sale_report',
                self.show_product_image_in_sale_report),
            product_restriction=ICP.get_bool(
                'sale_stock_restrict.product_restriction'),
            check_stock=ICP.get_str(
                'sale_stock_restrict.check_stock', False) or False,
            automate_print_invoices=ICP.get_bool('automate_print_invoices'),
            automate_invoice=ICP.get_bool('automate_invoice'),
            automate_validate_invoice=ICP.get_bool(
                'automate_validate_invoice'),
        )
        return res
