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
import json

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.builtin_records import register_builtin

BUILTIN_TEMPLATES = (
    {
        "key": "contact_card", "name": "Business card or contact details", "model": "res.partner",
        "fields": (
            ("name", "Full name of the person, or of the company when no person is named", True),
            ("function", "Job title", False),
            ("company_name", "Company the person works for", False),
            ("email", "", False), ("phone", "", False), ("website", "", False),
            ("street", "", False), ("city", "", False), ("zip", "", False),
            ("country_id", "Country name", False),
        ),
    },
    {
        "key": "vendor_bill", "name": "Vendor bill", "model": "account.move",
        "defaults": {"move_type": "in_invoice"},
        "fields": (
            ("partner_id", "Vendor: the company that issued the bill", True),
            ("ref", "Bill number as printed by the vendor", False),
            ("invoice_date", "Date of the bill", False),
            ("invoice_date_due", "Payment due date", False),
            ("invoice_origin", "Purchase order number quoted on the bill", False),
        ),
        "line_field": "invoice_line_ids",
        "lines": (("name", "Description", True), ("quantity", "", False), ("price_unit", "Unit price without tax", False)),
    },
    {
        "key": "receipt", "name": "Purchase receipt", "model": "account.move",
        "defaults": {"move_type": "in_receipt"},
        "fields": (
            ("partner_id", "Shop or vendor", False),
            ("ref", "Receipt number", False),
            ("invoice_date", "Date of the receipt", False),
        ),
        "line_field": "invoice_line_ids",
        "lines": (("name", "Description", True), ("quantity", "", False), ("price_unit", "Unit price", False)),
    },
    {
        "key": "resume", "name": "Resume", "model": "hr.applicant",
        "instructions": "Extract facts only. Do not rate, rank or judge the candidate.",
        "fields": (
            ("partner_name", "Full name of the candidate", True),
            ("email_from", "", False), ("partner_phone", "", False), ("linkedin_profile", "", False),
            ("applicant_notes", "Neutral summary of experience, education and skills in a few lines", False),
        ),
    },
    {
        "key": "lead_email", "name": "Lead from an e-mail", "model": "crm.lead",
        "fields": (
            ("name", "Short title saying what the sender wants", True),
            ("contact_name", "Name of the sender", False),
            ("partner_name", "Company of the sender", False),
            ("email_from", "", False), ("phone", "", False),
            ("expected_revenue", "Budget or order value, when stated", False),
            ("description", "What the sender asks for, in a few lines", False),
        ),
    },
)


class AiKitExtractTemplate(models.Model):
    _name = "ai.kit.extract.template"
    _description = "AI Kit Document Template"
    _order = "sequence, name, id"

    name = fields.Char(required=True, translate=True)
    key = fields.Char(readonly=True, copy=False, help="Set on the templates AI Kit ships.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    model_id = fields.Many2one(
        "ir.model", string="Creates", required=True, ondelete="cascade",
        domain=[("transient", "=", False), ("abstract", "=", False)],
        help="Kind of record a document read with this template becomes.",
    )
    model_name = fields.Char(related="model_id.model", string="Model Name")
    instructions = fields.Text(help="Extra guidance for the model, for example how your vendors lay out their bills.")
    default_values = fields.Text(
        string="Fixed Values", help='JSON object of values every created record gets, for example {"move_type": "in_invoice"}.',
    )
    field_ids = fields.One2many(
        "ai.kit.extract.field", "template_id", string="Fields", domain=[("is_line", "=", False)], copy=True,
    )
    line_field_id = fields.Many2one(
        "ir.model.fields", string="Lines Field", ondelete="cascade",
        domain="[('model_id', '=', model_id), ('ttype', '=', 'one2many')]",
        help="Set it to also read a table of lines, such as the lines of a bill.",
    )
    line_model_name = fields.Char(related="line_field_id.relation", string="Lines Model")
    line_ids = fields.One2many(
        "ai.kit.extract.field", "template_id", string="Line Columns", domain=[("is_line", "=", True)], copy=True,
    )

    _key_uniq = models.Constraint("UNIQUE (key)", "A template with this key already exists.")

    @api.constrains("default_values")
    def _check_default_values(self):
        for template in self:
            template._defaults()

    def _defaults(self):
        self.ensure_one()
        if not self.default_values:
            return {}
        try:
            values = json.loads(self.default_values)
        except ValueError as error:
            raise ValidationError(self.env._("Fixed values must be a JSON object.")) from error
        if not isinstance(values, dict):
            raise ValidationError(self.env._("Fixed values must be a JSON object."))
        return values

    @api.model
    def _ensure_defaults(self):
        """Create the built-in templates whose app is installed and that do not exist yet.

        Called when templates are listed, so installing Invoicing, CRM or Recruitment
        later brings its templates without any upgrade.
        """
        # sudo: shipping defaults is done on behalf of whoever opens the feature first.
        # lang=None: the shipped names are the English source the translations hang on.
        Template = self.sudo().with_context(active_test=False, lang=None)
        known = set(Template.search([("key", "!=", False)]).mapped("key"))
        IrModel = self.env["ir.model"].sudo()
        Fields = self.env["ir.model.fields"].sudo()
        vals_list = []
        for sequence, spec in enumerate(BUILTIN_TEMPLATES, start=1):
            if spec["key"] in known or spec["model"] not in self.env:
                continue
            Model = self.env[spec["model"]]
            rows = [
                Command.create({
                    "field_id": Fields._get(spec["model"], name).id, "hint": hint, "required": required,
                    "sequence": index,
                })
                for index, (name, hint, required) in enumerate(spec["fields"]) if name in Model._fields
            ]
            line_field = spec.get("line_field")
            line_rows = []
            if line_field and line_field in Model._fields:
                relation = Model._fields[line_field].comodel_name
                line_rows = [
                    Command.create({
                        "field_id": Fields._get(relation, name).id, "hint": hint, "required": required,
                        "sequence": index, "is_line": True,
                    })
                    for index, (name, hint, required) in enumerate(spec.get("lines", ()))
                    if name in self.env[relation]._fields
                ]
            vals_list.append({
                "key": spec["key"],
                "name": spec["name"],
                "sequence": sequence,
                "model_id": IrModel._get_id(spec["model"]),
                "instructions": spec.get("instructions"),
                "default_values": json.dumps(spec["defaults"]) if spec.get("defaults") else False,
                "line_field_id": Fields._get(spec["model"], line_field).id if line_rows else False,
                "field_ids": rows,
                "line_ids": line_rows,
            })
        register_builtin(Template.create(vals_list), "extract_template")

    @api.model
    def action_open_list(self):
        """Open the templates, first adding those of apps installed since the last visit."""
        self.browse().check_access("write")
        self._ensure_defaults()
        # sudo: built-in templates made before they carried an external id get one here.
        shipped = [spec["key"] for spec in BUILTIN_TEMPLATES]
        register_builtin(
            self.sudo().with_context(active_test=False).search([("key", "in", shipped)]), "extract_template",
        )
        return self.env["ir.actions.act_window"]._for_xml_id("ai_kit_community.ai_kit_extract_template_action")

    @api.model
    def get_for_upload(self):
        """Templates the current user can use: those creating a record they may create."""
        self._ensure_defaults()
        return [
            {"id": template.id, "name": template.name, "model": template.model_id.name}
            for template in self.search([])
            if template.model_name in self.env and self.env[template.model_name].has_access("create")
        ]
