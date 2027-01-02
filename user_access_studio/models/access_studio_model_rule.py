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

# Odoo itself reads these models for every user: blocking or limiting them
# would break the whole interface instead of protecting data.
PROTECTED_MODELS = frozenset({'res.users', 'res.groups', 'res.company', 'res.lang', 'res.currency'})


def is_protected(model_name):
    return model_name in PROTECTED_MODELS or model_name.startswith(('ir.', 'bus.', 'base.'))


class AccessStudioModelRule(models.Model):
    """Operations a profile forbids on a whole model."""
    _name = 'access.studio.model.rule'
    _description = 'Model Restriction'
    _inherit = ['access.studio.rule.mixin']

    no_read = fields.Boolean(string="No Access", help="Hide the model and its menus completely.")
    is_readonly = fields.Boolean(string="Read-Only", help="Same as No Create, No Edit and No Delete.")
    no_create = fields.Boolean(string="No Create")
    no_write = fields.Boolean(string="No Edit")
    no_unlink = fields.Boolean(string="No Delete")
    no_copy = fields.Boolean(string="No Duplicate")
    no_archive = fields.Boolean(string="No Archive", help="Forbid archiving and unarchiving.")
    no_import = fields.Boolean(string="No Import")
    no_export = fields.Boolean(string="No Export")

    _model_uniq = models.Constraint(
        'UNIQUE (profile_id, model_id)', "A profile can have only one line per model.")

    @api.constrains('no_read', 'model_id')
    def _check_no_read(self):
        for rule in self:
            if rule.no_read and is_protected(rule.model_id.model):
                raise ValidationError(self.env._(
                    "Odoo needs to read %s for every user, so access to it cannot be removed.",
                    rule.model_id.name))

    def _denied_operations(self):
        """Return the operations forbidden by this rule."""
        self.ensure_one()
        operations = {
            operation for operation in ('read', 'create', 'write', 'unlink', 'copy', 'archive', 'import', 'export')
            if self[f'no_{operation}']
        }
        if self.is_readonly:
            operations |= {'create', 'write', 'unlink'}
        return operations
