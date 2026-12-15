# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

"""Service charge fields on the Point of Sale settings."""
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    """Inherit res.config.settings to add service charges fields."""
    _inherit = 'res.config.settings'

    pos_is_service_charges = fields.Boolean(
        related='pos_config_id.is_service_charges', readonly=False,
        string="Service Charges", help="Enable service charges on POS orders.")
    pos_visibility_type = fields.Selection(
        related='pos_config_id.visibility_type', readonly=False,
        help="Apply the service charge globally or per session.")
    pos_service_charge = fields.Float(
        related='pos_config_id.service_charge', readonly=False,
        help="Default service charge to apply.")
    pos_service_product_id = fields.Many2one(
        'product.product', string='Service Product',
        compute='_compute_pos_service_product_id', store=True,
        readonly=False, domain="[('sale_ok', '=', True)]",
        help="Product used for the service charge line.")
    pos_service_charge_type = fields.Selection(
        related='pos_config_id.service_charge_type', readonly=False,
        help="Apply the service charge as a fixed amount or a percentage.")

    @api.depends('company_id', 'pos_is_service_charges', 'pos_config_id')
    def _compute_pos_service_product_id(self):
        """Compute the service product from the POS configuration, falling
        back to the default service charge product of the module."""
        default_product = self.env.ref(
            'service_charges_pos.product_product_service_charge',
            raise_if_not_found=False) or self.env['product.product']
        for res_config in self:
            service_product = (res_config.pos_config_id.service_product_id
                               or default_product)
            if res_config.pos_is_service_charges and (
                    not service_product.company_id
                    or service_product.company_id == res_config.company_id):
                res_config.pos_service_product_id = service_product
            else:
                res_config.pos_service_product_id = False
