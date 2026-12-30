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


class PharmaLicenseScope(models.Model):
    """Defines regulatory medicine license scopes and statutory classifications."""
    _name = 'pharma.license.scope'
    _description = 'Pharmaceutical License Scope & Medicine Classification'
    _order = 'sequence, id'

    name = fields.Char(
        string='License Scope Name',
        required=True,
        translate=True,
        help='Name of the license classification (e.g. Schedule H / Prescription Drugs).'
    )
    code = fields.Char(
        string='Scope Code',
        required=True,
        help='Technical code or statutory identifier (e.g. schedule_h, schedule_x).'
    )
    sequence = fields.Integer(
        default=10,
        help='Display priority in dropdowns and lists.'
    )
    description = fields.Text(
        string='Regulatory Description',
        help='Details regarding the medicine types, drug schedules, and storage requirements covered under this scope.'
    )
    active = fields.Boolean(
        default=True
    )
    product_count = fields.Integer(
        string='Products Count',
        compute='_compute_product_count',
        help='Number of products requiring this regulatory license scope.'
    )

    def _compute_product_count(self):
        for rec in self:
            rec.product_count = self.env['product.template'].search_count([
                ('license_scope_id', '=', rec.id)
            ])

