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
from odoo.exceptions import UserError, ValidationError
from odoo.tools import plaintext2html


class IrActionsServer(models.Model):
    _inherit = "ir.actions.server"

    state = fields.Selection(selection_add=[("ai_kit", "AI Kit")], ondelete={"ai_kit": "cascade"})
    ai_kit_allowed = fields.Boolean(
        string="Assistant May Run It",
        help="The AI Kit assistant may propose running this action; the user always approves first.",
    )
    ai_kit_task = fields.Selection(
        selection=[
            ("fill", "Fill fields (extract or classify)"),
            ("note", "Write an internal note"),
            ("smart_field", "Refresh a smart field"),
            ("assistant", "Hand the record to an assistant"),
        ],
        string="AI Task", default="fill",
    )
    ai_kit_prompt = fields.Text(string="AI Instructions")
    ai_kit_field_ids = fields.Many2many(
        "ir.model.fields", "ai_kit_server_action_field_rel", "action_id", "field_id",
        string="Fields To Fill", domain="[('model_id', '=', model_id), ('store', '=', True)]",
    )
    ai_kit_user_id = fields.Many2one(
        "res.users", string="Run AI As",
        help="The AI reads and writes with this user's access rights and budget, whoever triggers the action.",
    )
    ai_kit_model_id = fields.Many2one("ai.kit.model", string="AI Model", ondelete="set null")
    ai_kit_smart_field_id = fields.Many2one("ai.kit.smart.field", string="Smart Field", ondelete="cascade")
    ai_kit_assistant_id = fields.Many2one("ai.kit.assistant", string="Assistant", ondelete="cascade")
    ai_kit_queue = fields.Boolean(
        string="Run In Background", default=True,
        help="Records are processed by the AI Kit job queue instead of making the user wait.",
    )

    @api.constrains(
        "state", "ai_kit_task", "ai_kit_user_id", "ai_kit_field_ids", "ai_kit_prompt", "ai_kit_smart_field_id",
        "ai_kit_assistant_id",
    )
    def _check_ai_kit(self):
        for action in self.filtered(lambda action: action.state == "ai_kit"):
            if not action.ai_kit_user_id:
                raise ValidationError(self.env._("Choose the user the AI runs as."))
            if action.ai_kit_task == "smart_field":
                if not action.ai_kit_smart_field_id:
                    raise ValidationError(self.env._("Choose the smart field to refresh."))
                continue
            if not (action.ai_kit_prompt or "").strip():
                raise ValidationError(self.env._("Write the instructions for the AI."))
            if action.ai_kit_task == "assistant" and not action.ai_kit_assistant_id:
                raise ValidationError(self.env._("Choose the assistant the record is handed to."))
            if action.ai_kit_task == "fill" and not action.ai_kit_field_ids:
                raise ValidationError(self.env._("Choose the fields the AI fills."))

    def _run_action_ai_kit_multi(self, eval_context=None):
        records = eval_context.get("records") or eval_context.get("record")
        if not records:
            return False
        if self.ai_kit_task == "smart_field":
            self.ai_kit_smart_field_id._mark_stale(records)
        elif self.ai_kit_queue:
            self.env["ai.kit.job"]._enqueue(self.name, records._name, records.ids, self.ai_kit_user_id, action=self)
        else:
            run_as = records.with_user(self.ai_kit_user_id)
            for record in run_as:
                self.with_env(run_as.env).sudo()._ai_kit_process(record)
        return False

    def _ai_kit_process(self, record):
        """Apply the AI task to one record; ``record`` is bound to the run-as user."""
        self.ensure_one()
        engine = record.env["ai.kit.engine"]
        if self.ai_kit_task == "assistant":
            self.ai_kit_assistant_id._run_on_record(record, self.ai_kit_prompt, "automation")
        elif self.ai_kit_task == "fill":
            record.check_access("write")
            values = engine._extract_values(
                record, self.ai_kit_field_ids.mapped("name"), self.ai_kit_prompt, "automation",
                model=self.ai_kit_model_id or None,
            )
            if values:
                record.write(values)
        elif self.ai_kit_task == "note":
            if "message_ids" not in record._fields:
                raise UserError(record.env._("This document has no discussion to write a note on."))
            _label, context_text = engine._build_record_context(record._name, record.id)
            answer = engine._generate(
                "automation",
                [
                    {"role": "system", "content": engine._system_prompt("writing")},
                    {"role": "user", "content": engine._wrap_context(context_text, self.ai_kit_prompt)},
                ],
                model=self.ai_kit_model_id or None, res_model=record._name, res_id=record.id,
            )
            if answer["text"].strip():
                # plaintext2html escapes the text, so the body is safe markup.
                record.message_post(
                    body=plaintext2html(answer["text"].strip()), message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
