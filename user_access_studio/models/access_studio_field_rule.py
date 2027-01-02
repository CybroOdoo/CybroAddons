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


class AccessStudioFieldRule(models.Model):
    """A field a profile hides, locks or makes required."""
    _name = 'access.studio.field.rule'
    _description = 'Field Restriction'
    _inherit = ['access.studio.rule.mixin']

    field_id = fields.Many2one(
        'ir.model.fields', string="Field", required=True, ondelete='cascade',
        domain="[('model_id', '=', model_id), ('name', 'not in', ('id', 'display_name'))]")
    field_name = fields.Char(related='field_id.name', string="Field Name")
    access = fields.Selection([
        ('hidden', "Hidden"),
        ('readonly', "Read-only"),
        ('required', "Required"),
    ], required=True, default='hidden')

    _field_uniq = models.Constraint(
        'UNIQUE (profile_id, field_id, access)', "This field is already restricted in the profile.")

    @api.constrains('field_id', 'model_id')
    def _check_field_id(self):
        for rule in self:
            if rule.field_id.model_id != rule.model_id:
                raise ValidationError(self.env._("The field must belong to the model of the line."))
            if rule.field_id.name in ('id', 'display_name'):
                raise ValidationError(self.env._("Odoo needs this field to show the record."))

    @api.onchange('model_id')
    def _onchange_model_id(self):
        if self.field_id.model_id != self.model_id:
            self.field_id = False
