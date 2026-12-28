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


class ResConfigSettings(models.TransientModel):
    """Centralized Textile ERP module and workflow configuration settings."""

    _inherit = 'res.config.settings'

    module_textile_weaving = fields.Boolean(
        string='Weaving',
        help='Install the Textile Weaving module.',
    )
    module_textile_spinning = fields.Boolean(
        string='Spinning',
        help='Install the Textile Spinning module.',
    )
    module_textile_knitting = fields.Boolean(
        string='Knitting',
        help='Install the Textile Knitting module.',
    )
    create_mo_on_receipt = fields.Boolean(
        string='Create MO on Receipt Validation',
        config_parameter='textile_base.create_mo_on_receipt',
        help=(
            'When enabled, confirming Weaving or Spinning Plans with material shortages '
            'generates Purchase Orders and creates the Manufacturing Order only after the '
            'incoming receipt is validated. When disabled, confirming creates the '
            'Manufacturing Order immediately using the standard Odoo flow.'
        ),
    )
    enable_material_requisition = fields.Boolean(
        string='Enable Material Requisition Slips',
        config_parameter='textile_base.enable_material_requisition',
        help=(
            'When enabled, activates Material Requisition Slips (request, approval, '
            'store issue, shortage PO, and printable PDF slip) across Weaving and Spinning. '
            'When disabled, the standard workflow is used.'
        ),
    )
    enable_knitting_batch_assignment = fields.Boolean(
        string='Enable Batch Assignment',
        config_parameter='textile_knitting.enable_batch_assignment',
        help=(
            'When enabled, shows machine batch capacity and batch size options and splits '
            'Manufacturing / Knitting Orders into capacity-fitting batches across Knitting, '
            'Weaving, and Spinning.'
        ),
    )
    auto_create_textile_planning = fields.Boolean(
        string='Auto-Create Textile Plannings',
        config_parameter='textile_base.auto_create_textile_planning',
        help='Automatically create textile planning records when confirming a Sales Order with textile lines.',
    )
    module_textile_quality = fields.Boolean(
        string='Quality Control',
        help='Install Textile Quality to enable control points, quality checks, and quality alerts.',
    )
    module_textile_gatepass = fields.Boolean(
        string='Gate Pass',
        help=(
            'Install Textile Gate Pass to enable numbered inward and outward '
            'gate pass slips for receipts and deliveries.'
        ),
    )
    module_textile_commission = fields.Boolean(
        string='Sales Commission',
        help=(
            'Install Textile Sales Commission to enable salesperson and sales team '
            'commission plans, targets, and reports.'
        ),
    )
    module_textile_waste = fields.Boolean(
        string='Waste Management',
        help=(
            'Install Textile Waste Management to track usable waste, saleable scrap, '
            'and disposal across textile operations.'
        ),
    )
