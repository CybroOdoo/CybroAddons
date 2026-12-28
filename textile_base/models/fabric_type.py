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
from odoo.exceptions import ValidationError


class TextileFabricType(models.Model):
    """Master record classifying fabric types used across textile products."""

    _name = 'textile.fabric.type'
    _description = 'Fabric Type'
    _order = 'name'

    name = fields.Char(
        string='Fabric Type',
        required=True,
        help='Name of the fabric type (e.g., Cotton, Polyester).',
    )
    code = fields.Char(
        help='Short code identifying the fabric type.',
    )
    description = fields.Text(
        help='Additional details about this fabric type.',
    )
    active = fields.Boolean(
        default=True,
        help='Uncheck to archive this fabric type without deleting it.',
    )

    @api.constrains('name')
    def _check_unique_name(self):
        """Ensure fabric type names are unique case-insensitively."""
        for record in self:
            if not record.name:
                continue
            duplicate = self.search([
                ('id', '!=', record.id),
                ('name', '=ilike', record.name.strip()),
            ], limit=1)
            if duplicate:
                raise ValidationError(
                    self.env._("Fabric type '%(name)s' already exists.", name=record.name),
                )
