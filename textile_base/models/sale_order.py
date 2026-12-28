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
from odoo.exceptions import UserError, ValidationError

FABRIC_TYPES = ('greige_fabric', 'finished_fabric')


class SaleOrderLine(models.Model):
    """Extend sale order lines with fabric shade, GSM, width, and process."""

    _inherit = 'sale.order.line'

    textile_process_type = fields.Selection(
        related='product_id.textile_process_type',
        string='Textile Process',
        store=True,
        readonly=False,
    )
    textile_shade = fields.Char(string='Shade')
    textile_gsm = fields.Float(string='GSM')
    textile_width = fields.Float(string='Width (in)')
    textile_composition = fields.Char(
        string='Composition',
        related='product_id.product_tmpl_id.material_composition',
    )

    @api.constrains('textile_gsm', 'textile_width')
    def _check_textile_measures(self):
        """Ensure fabric GSM and width values are non-negative."""
        for line in self:
            if line.textile_gsm < 0 or line.textile_width < 0:
                raise ValidationError(self.env._('GSM and Width cannot be negative.'))

    def _get_missing_fabric_details(self):
        """Require GSM and width on fabrics, plus shade on finished fabric."""
        self.ensure_one()
        material_type = self.product_id.product_tmpl_id.material_type
        if material_type not in FABRIC_TYPES:
            return []
        missing = []
        if material_type == 'finished_fabric' and not (self.textile_shade or '').strip():
            missing.append(self.env._('Shade'))
        if not self.textile_gsm:
            missing.append(self.env._('GSM'))
        if not self.textile_width:
            missing.append(self.env._('Width'))
        return missing


class SaleOrder(models.Model):
    """Extend sales orders with textile checks and transporter tracking."""

    _inherit = 'sale.order'

    has_textile_lines = fields.Boolean(
        compute='_compute_has_textile_lines',
        store=True,
    )
    is_textile_order = fields.Boolean(
        string='Textile Order',
        default=lambda self: bool(self.env.context.get('default_is_textile_order')),
        copy=True,
        tracking=True,
        help='Applies the textile fabric checks to this order.',
    )
    transporter_id = fields.Many2one(
        'res.partner',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )

    @api.depends('order_line.textile_process_type', 'order_line.display_type')
    def _compute_has_textile_lines(self):
        """Flag orders containing at least one textile process line."""
        for order in self:
            order.has_textile_lines = any(
                not line.display_type
                and line.textile_process_type
                and line.textile_process_type != 'none'
                for line in order.order_line
            )

    def action_confirm(self):
        """Validate textile requirements and optionally trigger plannings."""
        self.filtered('is_textile_order')._check_textile_requirements()
        res = super().action_confirm()
        if self.env['ir.config_parameter'].sudo().get_bool('textile_base.auto_create_textile_planning'):
            self.filtered('has_textile_lines').action_create_textile_plannings()
        return res

    def _check_textile_requirements(self):
        """Ensure required fabric specifications are present before confirm."""
        for order in self:
            problems = []
            order_lines = order.order_line.filtered(
                lambda order_line: not order_line.display_type and order_line.product_id,
            )
            for line in order_lines:
                missing = line._get_missing_fabric_details()
                if missing:
                    problems.append(f'{line.product_id.display_name}: {", ".join(missing)}')
            if problems:
                raise UserError(self.env._(
                    'Fill in the fabric details before confirming %(order)s:\n%(lines)s',
                    order=order.name,
                    lines='\n'.join(problems),
                ))

    def action_create_textile_plannings(self):
        """Extensible hook overridden by process modules for SO plannings."""
        return True
