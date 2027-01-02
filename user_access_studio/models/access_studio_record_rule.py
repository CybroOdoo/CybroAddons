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
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

from .access_studio_model_rule import is_protected


class AccessStudioRecordRule(models.Model):
    """Records of a model a profile leaves accessible."""
    _name = 'access.studio.record.rule'
    _description = 'Record Limit'
    _inherit = ['access.studio.rule.mixin']

    domain = fields.Char(
        string="Only Records Matching", required=True, default='[]',
        help="The operations ticked on this line only work on records matching this filter. "
             "You can use user, company_id, company_ids and time.")
    for_read = fields.Boolean(string="See", default=True)
    for_write = fields.Boolean(string="Edit", default=True)
    for_create = fields.Boolean(string="Create")
    for_unlink = fields.Boolean(string="Delete", default=True)

    @api.constrains('domain', 'model_id', 'for_read')
    def _check_domain(self):
        for rule in self:
            model_name = rule.model_id.model
            if rule.for_read and is_protected(model_name):
                raise ValidationError(self.env._(
                    "Odoo needs to read %s for every user, so its records cannot be hidden.",
                    rule.model_id.name))
            try:
                domain = Domain(safe_eval(rule.domain or '[]', self.env['ir.access']._eval_context()))
                domain.validate(self.env[model_name].sudo())
            except Exception as error:
                raise ValidationError(self.env._(
                    "The filter on %(model)s is not valid: %(error)s",
                    model=rule.model_id.name, error=error)) from error

    def _operations(self):
        """Return the operations limited by this rule."""
        self.ensure_one()
        return frozenset(
            operation for operation in ('read', 'write', 'create', 'unlink') if self[f'for_{operation}'])
