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

"""Service charge configuration on the Point of Sale."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class PosConfig(models.Model):
    """Inherit pos.config to add the service charge configuration."""
    _inherit = 'pos.config'

    is_service_charges = fields.Boolean(
        string="Service Charges", help="Enable service charges on POS orders.")
    visibility_type = fields.Selection(
        [('global', 'Global'), ('session', 'Session')],
        string='Visibility', default='global',
        help="Apply the service charge globally or per session.")
    service_charge = fields.Float(
        help="Default service charge to apply.", default=10.0)
    service_product_id = fields.Many2one(
        'product.product', domain="[('sale_ok', '=', True)]",
        help="Product used for the service charge line.")
    service_charge_type = fields.Selection(
        [('amount', 'Amount'), ('percentage', 'Percentage')],
        string='Type', default='amount',
        help="Apply the service charge as a fixed amount or a percentage.")

    @api.model
    def _default_service_charge_on_module_install(self):
        """Set the default service product on the POS configurations that
        have service charges enabled and no open session."""
        open_configs = self.env['pos.session'].search([
            ('state', '!=', 'closed'),
        ]).config_id
        configs = self.env['pos.config'].search([
            ('is_service_charges', '=', True),
        ]) - open_configs
        product = self.env.ref(
            'service_charges_pos.product_product_service_charge',
            raise_if_not_found=False)
        for config in configs:
            config.service_product_id = product if product and (
                not product.company_id
                or product.company_id == config.company_id) else False

    def open_ui(self):
        """Check that a service product is set when service charges are
        enabled before opening a new session."""
        for config in self:
            if not config.current_session_id and (
                    config.is_service_charges
            ) and not config.service_product_id:
                raise UserError(self.env._(
                    'A service product is needed to use the Service Charge '
                    'feature. Go to Point of Sale > Configuration > Settings '
                    'to set it.'))
        return super().open_ui()

    def _get_special_products(self):
        """Add the service products to the POS special products."""
        res = super()._get_special_products()
        return res | self.env['pos.config'].search([
            ('service_product_id', '!=', False),
        ]).service_product_id
