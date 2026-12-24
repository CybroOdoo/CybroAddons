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

EXTRACTABLE_TYPES = (
    "char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime", "selection", "many2one",
)


class AiKitExtractField(models.Model):
    _name = "ai.kit.extract.field"
    _description = "AI Kit Document Template Field"
    _order = "sequence, id"

    template_id = fields.Many2one("ai.kit.extract.template", required=True, ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    is_line = fields.Boolean(string="Line Column")
    field_id = fields.Many2one("ir.model.fields", string="Field", required=True, ondelete="cascade")
    field_name = fields.Char(related="field_id.name", string="Technical Name")
    hint = fields.Char(help="Tell the model where to find the value or how it is written.")
    required = fields.Boolean(help="The review screen warns when the document does not show this value.")

    @api.constrains("field_id", "is_line", "template_id")
    def _check_field_id(self):
        for row in self:
            template = row.template_id
            expected = template.line_model_name if row.is_line else template.model_name
            if row.field_id.model != expected:
                raise ValidationError(self.env._(
                    "Field %(field)s does not belong to %(model)s.", field=row.field_id.name, model=expected,
                ))
            if row.field_id.ttype not in EXTRACTABLE_TYPES:
                raise ValidationError(self.env._("Field %s is of a type that cannot be read from a document.", row.field_id.name))
