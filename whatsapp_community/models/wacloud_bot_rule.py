# -*- coding: utf-8 -*-
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class WaCloudBotRule(models.Model):
    _name = "wacloud.bot.rule"
    _description = "WhatsApp Bot Rule"
    _order = "sequence, id"

    bot_id = fields.Many2one("wacloud.bot", required=True, ondelete="cascade")
    name = fields.Char(required=True)
    trigger_type = fields.Selection([
        ("welcome", "Welcome"), ("keyword", "Keyword"),
        ("regex", "Regex"), ("any", "Any"),
    ], default="keyword", required=True)
    keywords = fields.Char(help="comma-separated")
    match_type = fields.Selection([
        ("contains", "Contains"), ("exact", "Exact"), ("starts_with", "Starts with"),
    ], default="contains")
    sequence = fields.Integer(default=10)
    response_type = fields.Selection([
        ("text", "Text"), ("template", "Template"),
        ("menu", "Menu"), ("handoff", "Human handoff"),
        ("lookup", "Record Lookup"),
    ], default="text", required=True)
    response_text = fields.Text()
    template_id = fields.Many2one("wacloud.template")
    menu_id = fields.Many2one("wacloud.bot.menu")
    active = fields.Boolean(default=True)

    # -- record lookup: self-service "check my own record" replies ---------
    lookup_model_id = fields.Many2one(
        "ir.model", string="Model to Search",
        help="The model to look a record up in, e.g. Sales Order.")
    lookup_search_field = fields.Char(
        string="Search Field",
        help="Technical field name to match the extracted value against, e.g. name")
    lookup_pattern = fields.Char(
        string="Extraction Pattern",
        help="Regex applied to the customer's message to pull out the value to "
             "search for. Use a capture group if the match includes extra text, "
             "e.g. (S\\d{5}) to pull 'S00023' out of 'track my order S00023'.")
    lookup_partner_field = fields.Char(
        string="Customer Field", default="partner_id",
        help="Field on the searched model linking it to the customer's partner. "
             "Always enforced as a search filter so a customer can only ever "
             "look up their own records.")
    lookup_found_text = fields.Text(
        string="Found Reply",
        help="Reply sent when a matching record is found. Use {{field.path}} "
             "placeholders resolved against the record, e.g. "
             "'Order {{name}}: {{state}}, total {{amount_total}}.'")
    lookup_not_found_text = fields.Text(
        string="Not Found Reply", default="We couldn't find that linked to your account.")

    @api.constrains("response_type", "lookup_model_id", "lookup_search_field",
                     "lookup_pattern", "lookup_found_text")
    def _check_lookup_config(self):
        for rule in self.filtered(lambda r: r.response_type == "lookup"):
            missing = [label for field, label in (
                ("lookup_model_id", self.env._("Model to Search")),
                ("lookup_search_field", self.env._("Search Field")),
                ("lookup_pattern", self.env._("Extraction Pattern")),
                ("lookup_found_text", self.env._("Found Reply")),
            ) if not rule[field]]
            if missing:
                raise ValidationError(self.env._(
                    "Rule '%(name)s' is set to Record Lookup but is missing: %(missing)s.",
                    name=rule.name, missing=missing))
            try:
                re.compile(rule.lookup_pattern)
            except re.error as exc:
                raise ValidationError(self.env._(
                    "Invalid Extraction Pattern regex in rule '%(name)s': %(error)s",
                    name=rule.name, error=exc)) from exc
