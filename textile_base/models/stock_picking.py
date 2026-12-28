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
from odoo import fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    """Extend pickings with transporter tracking and quality validation."""

    _inherit = 'stock.picking'

    transporter_id = fields.Many2one(
        'res.partner',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )
    lr_no = fields.Char(string='LR / GR No.', copy=False, tracking=True)
    vehicle_no = fields.Char(string='Vehicle No.', copy=False, tracking=True)

    def _check_failed_delivery_quality(self):
        """Block outgoing sales deliveries if any quality check failed."""
        if 'quality_check_ids' not in self._fields:
            return
        for picking in self:
            if picking.picking_type_code != 'outgoing' or not picking.sale_id:
                continue
            failed = picking.sudo().quality_check_ids.filtered(
                lambda check: check.quality_state == 'fail',
            )
            if failed:
                raise UserError(self.env._(
                    'Delivery %(picking)s cannot be validated. Failed quality checks: %(checks)s',
                    picking=picking.display_name,
                    checks=', '.join(failed.mapped('name')),
                ))

    def button_validate(self):
        """Verify delivery quality checks before validating transfers."""
        if not self.env.context.get('skip_quality_checks'):
            self._check_failed_delivery_quality()
        return super().button_validate()
