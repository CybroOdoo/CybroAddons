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
from odoo.fields import Domain

from ..tools.builtin_records import register_builtin

# key, model, name, prompt; created while the model is installed
BUILTIN_ACTIONS = (
    ("partner_duplicates", "res.partner", "Find duplicates",
     "Check whether this contact has duplicates. List them with the reason each one looks the same, and say which one I should keep. Do not merge or delete anything."),
    ("lead_summary", "crm.lead", "Summarise this lead",
     "Summarise this lead in five lines at most: who they are, what they want, where the discussion stands and what is blocking."),
    ("lead_score", "crm.lead", "Score this lead",
     "Score this lead from 0 to 100 for its chance of closing, using only its data and its discussion. Give the three main reasons, each tied to a fact. Then propose setting its priority accordingly."),
    ("lead_next_step", "crm.lead", "Suggest the next step",
     "Based on the latest discussion, what is the best next step for this lead? Propose it as an activity with a due date."),
    ("lead_duplicates", "crm.lead", "Find duplicates",
     "Check whether this lead duplicates another lead or an existing contact. List what you find with the reason, and suggest what to merge. Do not merge or delete anything."),
    ("lead_quote", "sale.order", "Summarise this quotation",
     "Summarise this quotation: customer, what is offered, total, validity, and anything unusual."),
    ("order_follow_up", "sale.order", "Draft a follow-up",
     "Draft a short, friendly follow-up message to the customer about this quotation. Propose sending it on the quotation."),
    ("bill_check", "account.move", "Check this bill",
     "Check this vendor bill with check_bill and tell me what needs my attention before I post it."),
    ("bill_accounts", "account.move", "Suggest accounts and taxes",
     "Use check_bill to see which accounts and taxes this vendor's bills usually use. For each line that has no tax or looks wrongly booked, propose the change. Leave lines that already look right."),
    ("invoice_reminder", "account.move", "Draft a payment reminder",
     "If this is an unpaid customer invoice, draft a polite payment reminder quoting the invoice number, the amount still due and the due date, and propose sending it on the invoice. Otherwise tell me why no reminder is needed."),
    ("entry_explain", "account.move", "Explain this entry",
     "Explain this accounting entry in plain language for someone who is not an accountant."),
)
# HR helpers describe and draft; none of them rates, scores or ranks a person.
HR_ACTIONS = (
    ("applicant_summary", "hr.applicant", "Summarise this application",
     "Summarise this application in five lines at most: the role applied for, relevant experience and skills as stated, availability, and what is still missing from the file. State facts only: do not rate, score or rank the candidate and give no opinion on whether to hire."),
    ("applicant_questions", "hr.applicant", "Draft interview questions",
     "Draft eight interview questions for this application, based on the job and on what the application says. Mix questions about experience, skills and motivation. Do not ask about age, health, family, origin, religion or any other protected ground, and do not rate the candidate."),
    ("applicant_reply", "hr.applicant", "Draft a reply to the candidate",
     "Draft a short, courteous message to this candidate about the current stage of their application, then propose sending it on the application. Do not promise an outcome."),
    ("job_description", "hr.job", "Draft the job description",
     "Draft a clear job description for this position: summary, responsibilities, required skills, nice-to-have skills. Use inclusive wording and list only requirements that matter for the job."),
    ("employee_onboarding", "hr.employee", "Draft an onboarding checklist",
     "Draft an onboarding checklist for this employee's first two weeks, based on their job position and department. Keep it practical."),
)
REQUIREMENT_CHECK = (
    "applicant_requirements", "hr.applicant", "Check the resume against the job",
    "Compare the resume with the job's requirements, one by one, with the passage of the resume as evidence.",
)
LEAD_FROM_QUOTE = (
    "lead_draft_quote", "crm.lead", "Draft a quotation from the last e-mail",
    "Read the latest customer message on this lead. Find the products they ask for, then propose a draft quotation: first the quotation itself for this customer, then one line per product with its quantity. Tell me about anything you could not match to a product.",
)


class AiKitQuickAction(models.Model):
    _name = "ai.kit.quick.action"
    _description = "AI Kit Quick Action"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    key = fields.Char(readonly=True, copy=False, help="Set on the actions AI Kit ships.")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    model_id = fields.Many2one(
        "ir.model", string="Shown On", required=True, ondelete="cascade",
        domain=[("transient", "=", False), ("abstract", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", string="Model Name", store=True, index=True)
    prompt = fields.Text(
        required=True, translate=True,
        help="What the assistant is asked when the action is chosen on a record. The record is sent along.",
    )
    group_ids = fields.Many2many("res.groups", string="Available To", help="Leave empty for every AI Kit user.")
    assistant_id = fields.Many2one(
        "ai.kit.assistant", string="Assistant", ondelete="cascade", index="btree_not_null",
        help="Custom assistant that answers. Leave empty for the general assistant.",
    )
    kind = fields.Selection(
        selection=[("prompt", "Ask the assistant"), ("requirement_check", "Check a resume against the job")],
        required=True, default="prompt",
    )

    _key_uniq = models.Constraint("UNIQUE (key)", "A quick action with this key already exists.")

    @api.model
    def _ensure_defaults(self):
        """Create the built-in actions of the apps that are installed and not known yet."""
        # sudo: shipping defaults is done on behalf of whoever opens the feature first.
        # lang=None: the shipped wording is the English source the translations hang on.
        Action = self.sudo().with_context(active_test=False, lang=None)
        known = set(Action.search([("key", "!=", False)]).mapped("key"))
        specs = [*BUILTIN_ACTIONS, *HR_ACTIONS, REQUIREMENT_CHECK]
        if "sale.order" in self.env:
            specs.append(LEAD_FROM_QUOTE)
        IrModel = self.env["ir.model"].sudo()
        if "hr.employee" in self.env:
            self.env["ai.kit.collection"]._ensure_hr_collection()
        created = Action.create([
            {
                "key": key, "model_id": IrModel._get_id(model), "name": name, "prompt": prompt, "sequence": index,
                "kind": "requirement_check" if key == REQUIREMENT_CHECK[0] else "prompt",
            }
            for index, (key, model, name, prompt) in enumerate(specs, start=1)
            if key not in known and model in self.env
        ])
        register_builtin(created, "quick_action")

    @api.model
    def action_open_list(self):
        """Open the quick actions, first adding those of apps installed since the last visit."""
        self.browse().check_access("write")
        self._ensure_defaults()
        # sudo: built-in actions made before they carried an external id get one here.
        shipped = [spec[0] for spec in (*BUILTIN_ACTIONS, *HR_ACTIONS, REQUIREMENT_CHECK, LEAD_FROM_QUOTE)]
        register_builtin(self.sudo().with_context(active_test=False).search([("key", "in", shipped)]), "quick_action")
        return self.env["ir.actions.act_window"]._for_xml_id("ai_kit_community.ai_kit_quick_action_action")

    @api.model
    def get_for_model(self, res_model):
        """Quick actions the current user may run on records of ``res_model``."""
        if not isinstance(res_model, str) or res_model not in self.env:
            return []
        self._ensure_defaults()
        assistants = self.env["ai.kit.assistant"].search([("state", "=", "published")])
        domain = Domain("model_name", "=", res_model) & (
            Domain("group_ids", "=", False) | Domain("group_ids", "in", self.env.user.all_group_ids.ids)
        )
        return [
            {
                "id": action.id,
                "name": action.name,
                "prompt": action.prompt,
                "kind": action.kind,
                # An assistant that was unpublished or is not offered to this user leaves the button out.
                "assistant_id": action.assistant_id.id,
            }
            for action in self.search(domain)
            if not action.assistant_id or action.assistant_id in assistants
        ]
