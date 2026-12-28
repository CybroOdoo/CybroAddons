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


class MrpWorkcenter(models.Model):
    """Extend work centers with fabric type, capacity, and equipment."""

    _inherit = 'mrp.workcenter'

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        help='Fabric type handled by this work center.',
    )
    max_capacity = fields.Float(
        help=(
            'Maximum batch capacity handled at one time on this machine '
            '(m for weaving, kg for spinning). Leave 0 for no limit.'
        ),
    )
    is_batch_assignment_enabled = fields.Boolean(
        string='Batch Assignment Enabled',
        compute='_compute_is_batch_assignment_enabled',
    )
    equipment_line_ids = fields.One2many(
        'mrp.workcenter.equipment',
        'workcenter_id',
        string='Equipment',
    )

    def _compute_is_batch_assignment_enabled(self):
        """Read whether textile batch assignment is enabled in settings."""
        enabled = self.env['ir.config_parameter'].sudo().get_bool(
            'textile_knitting.enable_batch_assignment',
        )
        for wc in self:
            wc.is_batch_assignment_enabled = enabled
