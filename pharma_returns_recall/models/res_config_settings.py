# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    """Exposes delivery, returns, complaint, and recall parameters in settings."""
    _inherit = 'res.config.settings'

    pharma_complaint_critical_days = fields.Integer(
        related='company_id.pharma_complaint_critical_days',
        readonly=False,
        string='Critical Complaint Response Days',
        help='Target calendar days allowed to investigate and close critical customer complaints.',
    )
    pharma_complaint_major_days = fields.Integer(
        related='company_id.pharma_complaint_major_days',
        readonly=False,
        string='Major Complaint Response Days',
        help='Target calendar days allowed to investigate and close major customer complaints.',
    )
    pharma_complaint_minor_days = fields.Integer(
        related='company_id.pharma_complaint_minor_days',
        readonly=False,
        string='Minor Complaint Response Days',
        help='Target calendar days allowed to investigate and close minor customer complaints.',
    )
    pharma_near_expiry_return_days = fields.Integer(
        related='company_id.pharma_near_expiry_return_days',
        readonly=False,
        string='Near-Expiry Return Threshold (Days)',
        help='Minimum remaining shelf life days required to allow restocking of returned goods.',
    )
    pharma_pv_user_id = fields.Many2one(
        related='company_id.pharma_pv_user_id',
        readonly=False,
        string='Pharmacovigilance Responsible',
        help=(
            'Designated officer notified immediately when Adverse Drug '
            'Reactions (ADR) are reported.'
        ),
    )
    pharma_returns_quarantine_location_id = fields.Many2one(
        related='company_id.pharma_returns_quarantine_location_id',
        readonly=False,
        string='Default Returns Quarantine Location',
        help=(
            'Warehouse location where returned goods are strictly isolated '
            'pending QA disposition.'
        ),
    )

