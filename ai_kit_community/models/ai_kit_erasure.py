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
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

ADMIN_GROUP = "ai_kit_community.ai_kit_community_group_admin"
ERASED = "[erased]"
MIN_TERM_LENGTH = 4
# model -> (text columns, JSON columns) searched for the person's identifiers
TEXT_TARGETS = {
    "ai.kit.conversation": (("name",), ("mask_map",)),
    "ai.kit.message": (
        ("content", "context_text", "context_label", "source_text", "final_content", "error_message"),
        ("citations",),
    ),
    "ai.kit.tool.call": (("name", "result", "summary", "lead_text"), ("arguments", "preview", "undo_data")),
    "ai.kit.trace.step": (("sent", "received"), ()),
    "ai.kit.usage": (("error_message",), ()),
    "ai.kit.run": (("prompt", "answer"), ()),
    "ai.kit.job": (("log", "prompt"), ()),
    "ai.kit.extraction": (("name", "source_text", "error"), ("result",)),
    "ai.kit.file.text": (("content",), ()),
    "ai.kit.chunk": (("content",), ()),
    "ai.kit.source": (("text",), ()),
    "ai.kit.scenario": (("prompt", "last_answer"), ()),
    "ai.kit.bot.session": (("visitor_name", "visitor_email"), ()),
    "ai.kit.bot.message": (("content",), ("citations",)),
    "ai.kit.channel.contact": (("name",), ()),
    "ai.kit.channel.message": (("text", "sender_name"), ()),
    "ai.kit.requirement.check": (("name", "requirements", "error"), ()),
    "ai.kit.requirement.line": (("requirement", "evidence"), ()),
    "ai.kit.audit.entry": (("action_name", "arguments", "summary"), ()),
}


class AiKitErasure(models.Model):
    _name = "ai.kit.erasure"
    _description = "AI Kit Personal Data Erasure"
    _order = "id desc"

    name = fields.Char(string="Reference", required=True, default=lambda self: self.env._("Erasure request"))
    partner_id = fields.Many2one(
        "res.partner", string="Contact", ondelete="set null",
        help="Content AI Kit stored about this contact's record is removed too.",
    )
    terms = fields.Text(
        string="Identifiers To Erase",
        help="One per line: names, e-mail addresses, phone numbers. Every occurrence in what AI Kit "
             "stored is replaced. This list is cleared once the erasure is done.",
    )
    state = fields.Selection(
        selection=[("draft", "To Do"), ("done", "Erased")], required=True, default="draft", readonly=True,
        copy=False,
    )
    report = fields.Text(readonly=True, copy=False)
    erased_on = fields.Datetime(readonly=True, copy=False)
    erased_by_id = fields.Many2one(
        "res.users", string="Erased By", ondelete="set null", readonly=True, copy=False,
    )

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        partner = self.partner_id
        if partner and not self.terms:
            self.terms = "\n".join(value for value in (partner.name, partner.email, partner.phone) if value)

    def _terms(self):
        self.ensure_one()
        terms = {line.strip() for line in (self.terms or "").splitlines()}
        short = sorted(term for term in terms if term and len(term) < MIN_TERM_LENGTH)
        if short:
            raise UserError(self.env._(
                "Identifiers shorter than %(count)s characters would erase unrelated text: %(terms)s",
                count=MIN_TERM_LENGTH, terms=short,
            ))
        return sorted((term for term in terms if term), key=len, reverse=True)

    def _matching_ids(self, model_name, columns, terms):
        """Ids of rows whose columns mention one of the terms, read straight from the table."""
        Model = self.env[model_name]
        conditions = [
            SQL("%s::text ILIKE %s", SQL.identifier(column), f"%{term.replace('%', r'\%').replace('_', r'\_')}%")
            for column in columns
            for term in terms
        ]
        if not conditions:
            return []
        # Raw SQL: one scan per table over text and JSON columns alike, which a domain cannot express.
        self.env.cr.execute(SQL(
            "SELECT id FROM %s WHERE %s", SQL.identifier(Model._table), SQL(" OR ").join(conditions),
        ))
        return [row[0] for row in self.env.cr.fetchall()]

    @api.model
    def _scrub(self, value, pattern):
        """Replace the identifiers inside a text or any JSON value."""
        if isinstance(value, str):
            return pattern.sub(ERASED, value)
        if isinstance(value, list):
            return [self._scrub(item, pattern) for item in value]
        if isinstance(value, dict):
            return {pattern.sub(ERASED, key): self._scrub(item, pattern) for key, item in value.items()}
        return value

    def _erase_terms(self, terms, apply):
        """Replace the identifiers everywhere AI Kit stores text. Returns ``{model description: rows}``."""
        counts = {}
        if not terms:
            return counts
        pattern = re.compile("|".join(re.escape(term) for term in terms), re.IGNORECASE)
        for model_name, (text_columns, json_columns) in TEXT_TARGETS.items():
            # sudo: an erasure covers every user's rows; the caller was checked to be an administrator.
            Model = self.env[model_name].sudo().with_context(active_test=False)
            Model.flush_model()
            ids = self._matching_ids(model_name, (*text_columns, *json_columns), terms)
            if not ids:
                continue
            counts[Model._description] = len(ids)
            if not apply:
                continue
            for record in Model.browse(ids):
                vals = {
                    name: self._scrub(record[name], pattern)
                    for name in (*text_columns, *json_columns)
                    if record[name]
                }
                if model_name == "ai.kit.audit.entry":
                    record._redact(vals)
                elif model_name == "ai.kit.chunk":
                    # The numbers of an embedding can give the text away: drop them with it.
                    record.write(dict(vals, embedding=False))
                else:
                    record.write(vals)
        return counts

    def _erase_partner(self, partner, apply):
        """Remove what AI Kit kept about the contact's own record."""
        counts = {}
        if not partner:
            return counts
        link = [("res_model", "=", "res.partner"), ("res_id", "=", partner.id)]
        # sudo: see _erase_terms.
        chunks = self.env["ai.kit.chunk"].sudo().search(link)
        messages = self.env["ai.kit.message"].sudo().search(link)
        usages = self.env["ai.kit.usage"].sudo().search(link)
        runs = self.env["ai.kit.run"].sudo().search(link)
        calls = self.env["ai.kit.tool.call"].sudo().search([("res_model", "=", "res.partner")]).filtered(
            lambda call: partner.id in (call.res_ids or [])
        )
        for records, label in (
            (chunks, self.env._("Knowledge passages about the contact")),
            (messages, self.env._("Questions asked about the contact")),
            (calls, self.env._("Actions on the contact")),
            (usages, self.env._("Usage rows linked to the contact")),
            (runs, self.env._("Runs on the contact")),
        ):
            if records:
                counts[label] = len(records)
        if apply:
            chunks.unlink()
            messages.write({"context_text": False, "context_label": False, "res_model": False, "res_id": False})
            calls.write({
                "arguments": {}, "preview": {}, "undo_data": False, "can_undo": False,
                "result": ERASED, "summary": ERASED, "res_ids": [],
            })
            usages.write({"res_model": False, "res_id": False})
            runs.write({"res_model": False, "res_id": False, "prompt": ERASED, "answer": ERASED})
        return counts

    def _process(self, apply):
        self.ensure_one()
        if not self.env.user.has_group(ADMIN_GROUP):
            raise AccessError(self.env._("Only AI Kit administrators can erase personal data."))
        if self.state != "draft":
            raise UserError(self.env._("This erasure was already carried out."))
        terms = self._terms()
        if not terms and not self.partner_id:
            raise UserError(self.env._("Choose a contact or list the identifiers to erase."))
        counts = self._erase_partner(self.partner_id, apply)
        counts.update(self._erase_terms(terms, apply))
        lines = [f"{label}: {count}" for label, count in counts.items()]
        return "\n".join(lines) or self.env._("Nothing stored by AI Kit matches.")

    def action_preview(self):
        """Count what would be erased, without changing anything."""
        self.ensure_one()
        self.report = self.env._("Would be erased:\n%s", self._process(apply=False))
        return True

    def action_erase(self):
        """Erase for good. Conversations stay, with the identifiers replaced."""
        self.ensure_one()
        report = self._process(apply=True)
        self.env["ai.kit.audit.entry"]._log_event(
            "erased", self.env._("Personal data erasure #%s", self.id), report.replace("\n", "; ")[:250],
        )
        self.write({
            "state": "done",
            "report": self.env._("Erased:\n%s", report),
            # The identifiers themselves must not outlive the erasure.
            "terms": False,
            "erased_on": fields.Datetime.now(),
            "erased_by_id": self.env.uid,
        })
        return True
