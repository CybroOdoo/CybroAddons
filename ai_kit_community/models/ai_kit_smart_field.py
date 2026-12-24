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
import ast

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

from .ai_kit_toolbox import ToolError

SMART_TYPES = (
    "char", "text", "html", "integer", "float", "monetary", "boolean", "date", "datetime",
    "selection", "many2one",
)


class AiKitSmartField(models.Model):
    _name = "ai.kit.smart.field"
    _description = "AI Kit Smart Field"
    _order = "model_name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    model_id = fields.Many2one(
        "ir.model", string="Model", required=True, ondelete="cascade", index=True,
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(string="Model Name", related="model_id.model", store=True, index=True)
    field_id = fields.Many2one(
        "ir.model.fields", string="Field To Fill", required=True, ondelete="cascade",
        domain="[('model_id', '=', model_id), ('store', '=', True), ('ttype', 'in', %s)]" % (list(SMART_TYPES),),
    )
    field_name = fields.Char(related="field_id.name", store=True)
    prompt = fields.Text(
        string="Instructions", required=True,
        help="What the value should be, in plain words. The record's own data is sent along.",
    )
    trigger = fields.Selection(
        selection=[
            ("manual", "On demand"),
            ("on_change", "When other fields change"),
        ],
        string="Fill", required=True, default="manual",
    )
    trigger_field_ids = fields.Many2many(
        "ir.model.fields", string="Watched Fields",
        domain="[('model_id', '=', model_id), ('store', '=', True), ('id', '!=', field_id)]",
        help="The value is marked out of date and filled again when one of these fields changes.",
    )
    user_id = fields.Many2one(
        "res.users", string="Run As", required=True, default=lambda self: self.env.user,
        help="Automatic and bulk fills read and write with this user's access rights, and count on their budget.",
    )
    ai_model_id = fields.Many2one("ai.kit.model", string="AI Model", ondelete="set null")
    filter_domain = fields.Char(string="Apply On", default="[]", help="Records covered by bulk fills.")
    view_id = fields.Many2one(
        "ir.ui.view", string="Show On Form", ondelete="set null",
        domain="[('model', '=', model_name), ('type', '=', 'form'), ('mode', '=', 'primary')]",
        help="Form view on which the AI badge and its buttons appear next to the field.",
    )
    badge_view_id = fields.Many2one("ir.ui.view", readonly=True, ondelete="set null", copy=False)
    automation_id = fields.Many2one("base.automation", readonly=True, ondelete="set null", copy=False)
    value_ids = fields.One2many("ai.kit.smart.value", "smart_field_id")
    stale_count = fields.Integer(compute="_compute_stale_count")

    _field_uniq = models.Constraint("UNIQUE (field_id)", "This field already has a smart field definition.")

    @api.depends("value_ids.state")
    def _compute_stale_count(self):
        counts = dict(self.env["ai.kit.smart.value"]._read_group(
            [("smart_field_id", "in", self.ids), ("state", "=", "stale")], ["smart_field_id"], ["__count"],
        ))
        for smart_field in self:
            smart_field.stale_count = counts.get(smart_field, 0)

    @api.constrains("field_id", "trigger_field_ids", "trigger", "model_id")
    def _check_fields(self):
        for smart_field in self:
            if smart_field.field_id.model_id != smart_field.model_id:
                raise ValidationError(self.env._("The field to fill must belong to the model."))
            smart_field._check_target()
            if smart_field.field_id.ttype not in SMART_TYPES:
                raise ValidationError(self.env._("This type of field cannot be filled by AI."))
            if smart_field.field_id in smart_field.trigger_field_ids:
                raise ValidationError(self.env._("A smart field cannot watch itself."))
            if smart_field.trigger == "on_change" and not smart_field.trigger_field_ids:
                raise ValidationError(self.env._("Choose the fields to watch."))

    def _check_target(self):
        """Refuse models the assistant itself may not change: technical, security and AI Kit's own."""
        self.ensure_one()
        try:
            # sudo: only the technical name is read; the deny-lists do not depend on who asks.
            self.env["ai.kit.toolbox"]._model(self.sudo().model_id.model, "write")
        except ToolError as error:
            raise ValidationError(self.env._(
                "Smart fields cannot be used on %(model)s: %(reason)s", model=self.sudo().model_id.name, reason=error,
            )) from None

    @api.onchange("model_id")
    def _onchange_model_id(self):
        self.field_id = False
        self.trigger_field_ids = False
        self.view_id = False

    # ------------------------------------------------------------------
    # Generated records: form badge and automation rule
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        smart_fields = super().create(vals_list)
        # Checked here, not in a constraint: constraints run as superuser and could not tell who asks.
        for smart_field in smart_fields:
            self.env["ai.kit.engine"]._check_run_as(smart_field.user_id)
        smart_fields._sync_generated()
        return smart_fields

    def write(self, vals):
        if vals.get("user_id") != self.env.uid:
            # Changing what is done in somebody else's name is as sensitive as choosing them.
            for smart_field in self:
                self.env["ai.kit.engine"]._check_run_as(smart_field.user_id)
        result = super().write(vals)
        if "user_id" in vals:
            for smart_field in self:
                self.env["ai.kit.engine"]._check_run_as(smart_field.user_id)
        if {"view_id", "field_id", "trigger", "trigger_field_ids", "active", "model_id", "name"} & vals.keys():
            self._sync_generated()
        return result

    def unlink(self):
        # sudo: the generated view and rule belong to the smart field and go with it.
        self.sudo().badge_view_id.unlink()
        automations = self.sudo().automation_id
        actions = automations.action_server_ids
        automations.unlink()
        actions.unlink()
        return super().unlink()

    def _sync_generated(self):
        """Keep the badge view and the automation rule in line with the definition."""
        # sudo: managing smart fields is an administrator right; views and rules need system rights.
        for smart_field in self.sudo():
            smart_field._sync_badge_view()
            smart_field._sync_automation()

    def _sync_badge_view(self):
        self.ensure_one()
        if not self.view_id or not self.active:
            self.badge_view_id.unlink()
            return
        arch = (
            "<data>"
            f"<xpath expr=\"(//field[@name='{self.field_name}'])[1]\" position=\"after\">"
            f"<widget name=\"ai_kit_smart_field\" smart_field=\"{self.id}\" field=\"{self.field_name}\"/>"
            "</xpath>"
            "</data>"
        )
        vals = {
            "name": f"ai_kit_community.smart_field.{self.id}",
            "model": self.model_name,
            "inherit_id": self.view_id.id,
            "mode": "extension",
            "priority": 99,
            "arch": arch,
        }
        if self.badge_view_id:
            self.badge_view_id.write(vals)
        else:
            self.badge_view_id = self.env["ir.ui.view"].create(vals)

    def _sync_automation(self):
        self.ensure_one()
        if self.trigger != "on_change" or not self.active:
            actions = self.automation_id.action_server_ids
            self.automation_id.unlink()
            actions.unlink()
            return
        vals = {
            "name": self.env._("AI Kit smart field: %s", self.name),
            "model_id": self.model_id.id,
            "trigger": "on_create_or_write",
            "trigger_field_ids": [fields.Command.set(self.trigger_field_ids.ids)],
        }
        if self.automation_id:
            self.automation_id.write(vals)
            return
        automation = self.env["base.automation"].create(vals)
        self.env["ir.actions.server"].create({
            "name": self.env._("Refresh smart field: %s", self.name),
            "model_id": self.model_id.id,
            "state": "ai_kit",
            "usage": "base_automation",
            "base_automation_id": automation.id,
            "ai_kit_task": "smart_field",
            "ai_kit_smart_field_id": self.id,
            "ai_kit_user_id": self.user_id.id,
        })
        self.automation_id = automation

    # ------------------------------------------------------------------
    # Filling
    # ------------------------------------------------------------------

    def _values_for(self, records):
        return self.env["ai.kit.smart.value"].sudo().search([  # sudo: state rows are written by the engine only
            ("smart_field_id", "=", self.id), ("res_id", "in", records.ids),
        ])

    def _set_state(self, records, vals):
        """Create or update the state rows of ``records``."""
        # sudo: state rows are written by the engine only.
        Value = self.env["ai.kit.smart.value"].sudo()
        existing = self._values_for(records)
        existing.write(vals)
        missing = set(records.ids) - set(existing.mapped("res_id"))
        Value.create([dict(vals, smart_field_id=self.id, res_id=res_id) for res_id in missing])

    def _fill(self, record, force=False):
        """Generate the value of one record as the current user.

        :returns: ``filled``, ``locked`` or ``empty``
        :raises UserError: when the model call fails or is refused
        """
        self.ensure_one()
        record.ensure_one()
        value_row = self._values_for(record)
        if value_row.is_locked and not force:
            return "locked"
        record.check_access("write")
        self._check_target()
        engine = self.env["ai.kit.engine"]
        values = engine._extract_values(
            record, [self.field_name], self.prompt, "smart_field", model=self.ai_model_id or None,
        )
        if self.field_name in values:
            # The context key keeps the smart field's own automation rule from firing on this write.
            record.with_context(ai_kit_smart_fill=True).write(values)
        self._set_state(record, {
            "state": "filled", "error": False, "generated_on": fields.Datetime.now(),
            "generated_by_id": self.env.uid,
        })
        return "filled" if self.field_name in values else "empty"

    def _mark_stale(self, records):
        """Flag values as out of date and queue their refresh."""
        self.ensure_one()
        if self.env.context.get("ai_kit_smart_fill") or not records:
            return
        locked = self._values_for(records).filtered("is_locked").mapped("res_id")
        records = records.filtered(lambda record: record.id not in locked)
        if not records:
            return
        self._set_state(records, {"state": "stale"})
        self.env["ai.kit.job"]._enqueue(
            self.env._("Smart field: %s", self.name), self.model_name, records.ids, self.sudo().user_id,
            smart_field=self,
        )

    def action_fill_all(self):
        """Queue a bulk fill of every record in scope."""
        self.ensure_one()
        self.check_access("write")
        Model = self.env[self.model_name].with_user(self.user_id)
        domain = Domain(self._parse_domain())
        ids = Model.search(domain).ids
        if not ids:
            raise UserError(self.env._("No record matches this smart field."))
        job = self.env["ai.kit.job"]._enqueue(
            self.env._("Smart field: %s", self.name), self.model_name, ids, self.user_id, smart_field=self,
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "ai.kit.job",
            "res_id": job.id,
            "views": [(False, "form")],
        }

    def _parse_domain(self):
        try:
            domain = ast.literal_eval(self.filter_domain or "[]")
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            raise UserError(self.env._("The \"Apply On\" filter is not a valid domain.")) from None
        return domain if isinstance(domain, list) else []

    # ------------------------------------------------------------------
    # Client API (form badge)
    # ------------------------------------------------------------------

    def _record(self, res_id, operation):
        self.ensure_one()
        if not isinstance(res_id, int) or res_id <= 0:
            raise UserError(self.env._("Save the record first."))
        record = self.env[self.model_name].browse(res_id).exists()
        if not record:
            raise UserError(self.env._("This record no longer exists."))
        record.check_access(operation)
        return record

    def get_state(self, res_id):
        """State of this smart field on one record, for the form badge."""
        self.ensure_one()
        # The badge is part of AI Kit: people outside it learn nothing about the field.
        self.check_access("read")
        record = self._record(res_id, "read")
        value_row = self._values_for(record)
        can_write = record.has_access("write") and self.env.user.has_group(
            "ai_kit_community.ai_kit_community_group_user",
        )
        return {
            "state": value_row.state or "empty",
            "is_locked": value_row.is_locked,
            "error": value_row.error or False,
            "generated_on": value_row.generated_on,
            "can_write": can_write,
            "name": self.name,
        }

    def action_generate(self, res_id):
        """Fill the field now, as the current user."""
        self.ensure_one()
        record = self._record(res_id, "write")
        try:
            self._fill(record, force=True)
        except (UserError, AccessError) as error:
            self._set_state(record, {"state": "failed", "error": str(error)})
            if isinstance(error, AccessError):
                raise
        return self.get_state(res_id)

    def set_lock(self, res_id, locked):
        """Protect a value from automatic refreshes (or release it)."""
        self.ensure_one()
        record = self._record(res_id, "write")
        self._set_state(record, {"is_locked": bool(locked)})
        return self.get_state(res_id)
