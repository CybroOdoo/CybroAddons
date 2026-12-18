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
#############################################################################
from __future__ import annotations

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class HospitalSpecialization(models.Model):
    """A medical specialization (e.g. Cardiology, Pediatrics) assignable to
    the employees holding the Doctor hospital role."""

    _name = 'hospital.specialization'
    _description = 'Medical Specialization'
    _order = 'name'

    name = fields.Char(string='Specialization', required=True, index='trigram')
    code = fields.Char(string='Code')
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint(
        'UNIQUE(name)',
        'A specialization with this name already exists.',
    )

    @api.constrains('name')
    def _check_unique_name(self):
        for rec in self:
            if rec.name:
                clean_name = rec.name.strip()
                dup = self.with_context(active_test=False).search([
                    ('id', '!=', rec.id),
                    ('name', '=ilike', clean_name),
                ], limit=1)
                if dup:
                    raise ValidationError(
                        _("A specialization with the name '%(name)s' already exists.", name=clean_name)
                    )

    @api.constrains('code')
    def _check_unique_code(self):
        for rec in self:
            if rec.code:
                clean_code = rec.code.strip()
                dup = self.with_context(active_test=False).search([
                    ('id', '!=', rec.id),
                    ('code', '=ilike', clean_code),
                ], limit=1)
                if dup:
                    raise ValidationError(
                        _("A specialization with the code '%(code)s' already exists.", code=clean_code)
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name'):
                vals['name'] = vals['name'].strip()
            if vals.get('code'):
                vals['code'] = vals['code'].strip().upper()
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('name'):
            vals['name'] = vals['name'].strip()
        if vals.get('code'):
            vals['code'] = vals['code'].strip().upper()
        return super().write(vals)

    def action_archive(self):
        """Archive specializations (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to archive medical specializations."))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive specializations (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to unarchive medical specializations."))
        return super().action_unarchive()
