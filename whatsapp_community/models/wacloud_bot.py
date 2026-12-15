# -*- coding: utf-8 -*-
import logging
import re

from odoo import fields, models

_logger = logging.getLogger(__name__)

FIELD_PLACEHOLDER_RE = re.compile(r"\{\{\s*([\w.]+)\s*\}\}")


class WaCloudBot(models.Model):
    _name = "wacloud.bot"
    _description = "WhatsApp Bot"

    name = fields.Char(required=True)
    account_id = fields.Many2one("wacloud.account")
    active = fields.Boolean(default=True)
    rule_ids = fields.One2many("wacloud.bot.rule", "bot_id")
    menu_ids = fields.One2many("wacloud.bot.menu", "bot_id")
    use_working_hours = fields.Boolean()
    work_days = fields.Char(help="comma-separated weekday numbers, 0=Monday .. 6=Sunday",
                             default="0,1,2,3,4")
    work_start = fields.Float(default=9.0)
    work_end = fields.Float(default=18.0)
    after_hours_message = fields.Text(default="Thanks! We're offline right now and will reply soon.")
    handoff_timeout_hours = fields.Integer(default=2)
    fallback_message = fields.Text(default="Sorry, I didn't understand. Type 'menu' for options.")

    def _process_inbound(self, account, partner, msg, message_rec):
        """Return True if the bot handled it (used by callers that care whether
        a human still needs to step in — the message is always posted to the
        contact's channel either way)."""
        self.ensure_one()
        Session = self.env["wacloud.bot.session"]
        session = Session._get_or_create(self, account, partner, msg.get("from"))
        if session.state == "handed_off":
            self._maybe_reset_handoff(session)
        session._register_interaction()
        if session.state == "handed_off":
            return False  # operator owns this conversation

        Msg = self.env["wacloud.message"]
        text = (message_rec.body or "").strip()
        selection = self._extract_interactive_id(msg)

        # 1) a reply to a menu we sent
        if selection and session.current_menu_id:
            opt = session.current_menu_id.option_ids.filtered(lambda o: o.option_id == selection)
            if opt:
                return self._run_option(account, partner, msg["from"], session, opt[0])

        # 2) working-hours gate
        if self.use_working_hours and not self._within_hours(account):
            Msg._send_outbound(account, partner, msg["from"], body=self.after_hours_message)
            return True

        # 3) keyword / welcome rule match
        rule = self._match_rule(text, first_contact=session.message_count <= 1)
        if rule:
            return self._run_rule(account, partner, msg["from"], session, rule, text)

        # 4) fallback
        Msg._send_outbound(account, partner, msg["from"], body=self.fallback_message)
        return True

    def _run_rule(self, account, partner, number, session, rule, text=""):
        Msg = self.env["wacloud.message"]
        if rule.response_type == "text":
            Msg._send_outbound(account, partner, number, body=rule.response_text)
        elif rule.response_type == "template" and rule.template_id:
            Msg._send_outbound(account, partner, number, template=rule.template_id)
        elif rule.response_type == "menu" and rule.menu_id:
            rule.menu_id._send(account, partner, number)
            session.current_menu_id = rule.menu_id.id
        elif rule.response_type == "handoff":
            session.state = "handed_off"
            return False
        elif rule.response_type == "lookup":
            self._run_lookup(account, partner, number, rule, text)
        return True

    def _run_lookup(self, account, partner, number, rule, text):
        """Self-service record lookup: extract a value from the customer's
        message, search it against `rule.lookup_model_id` restricted to this
        customer's own partner_id, and reply with the rendered result. Never
        searches without a partner match — an unlinked customer or no match
        both fall back to `lookup_not_found_text`."""
        Msg = self.env["wacloud.message"]
        record = None
        model_name = rule.lookup_model_id.model
        if partner and model_name in self.env and rule.lookup_pattern:
            try:
                match = re.search(rule.lookup_pattern, text or "", re.IGNORECASE)
            except re.error:
                _logger.warning("wacloud bot rule %s has invalid regex %r", rule.id, rule.lookup_pattern)
                match = None
            if match:
                value = match.group(1) if match.groups() else match.group(0)
                Model = self.env[model_name].sudo()
                if rule.lookup_search_field in Model._fields and rule.lookup_partner_field in Model._fields:
                    domain = [
                        # =ilike: exact match, but case-insensitive — a customer
                        # typing "s00023" must still find "S00023".
                        (rule.lookup_search_field, "=ilike", value),
                        (rule.lookup_partner_field, "=", partner.id),
                    ]
                    record = Model.search(domain, limit=1)
        if record:
            body = self._render_lookup_text(rule.lookup_found_text, record)
        else:
            body = rule.lookup_not_found_text
        Msg._send_outbound(account, partner, number, body=body)

    def _render_lookup_text(self, text, record):
        def resolve(m):
            value = record
            for part in m.group(1).split("."):
                if part.startswith("_") or not hasattr(value, "_fields") or part not in value._fields:
                    value = ""
                    break
                value = value[part]
                if value is None or value is False:
                    value = ""
                    break
            if isinstance(value, models.BaseModel):
                value = ", ".join(value.mapped("display_name")) if value else ""
            return str(value or "")
        return FIELD_PLACEHOLDER_RE.sub(resolve, text or "")

    def _run_option(self, account, partner, number, session, opt):
        Msg = self.env["wacloud.message"]
        if opt.next_action == "text":
            Msg._send_outbound(account, partner, number, body=opt.response_text)
        elif opt.next_action == "menu" and opt.next_menu_id:
            opt.next_menu_id._send(account, partner, number)
            session.current_menu_id = opt.next_menu_id.id
            return True
        elif opt.next_action == "handoff":
            session.state = "handed_off"
            return False
        elif opt.next_action == "end":
            session.state = "ended"
        session.current_menu_id = False
        return True

    def _maybe_reset_handoff(self, session):
        self.ensure_one()
        if not session.last_interaction_at:
            return
        elapsed = fields.Datetime.now() - session.last_interaction_at
        if elapsed.total_seconds() >= self.handoff_timeout_hours * 3600:
            session.state = "active"
            session.current_menu_id = False

    def _match_rule(self, text, first_contact):
        self.ensure_one()
        rules = self.rule_ids.filtered("active").sorted("sequence")
        if first_contact:
            welcome = rules.filtered(lambda r: r.trigger_type == "welcome")
            if welcome:
                return welcome[0]
        lowered = (text or "").strip().lower()
        for rule in rules:
            if rule.trigger_type == "welcome":
                continue
            if rule.trigger_type == "any":
                return rule
            if rule.trigger_type == "regex":
                if rule.keywords:
                    try:
                        if re.search(rule.keywords, text or "", re.IGNORECASE):
                            return rule
                    except re.error:
                        _logger.warning("wacloud bot rule %s has invalid regex %r", rule.id, rule.keywords)
                continue
            if rule.trigger_type == "keyword":
                keywords = [k.strip().lower() for k in (rule.keywords or "").split(",") if k.strip()]
                for kw in keywords:
                    if rule.match_type == "exact" and lowered == kw:
                        return rule
                    if rule.match_type == "starts_with" and lowered.startswith(kw):
                        return rule
                    if rule.match_type == "contains" and kw in lowered:
                        return rule
        return None

    def _within_hours(self, account=None):
        self.ensure_one()
        tz = (
            (account.company_id.partner_id.tz if account else False)
            or self.env.user.tz
            or "UTC"
        )
        now = fields.Datetime.context_timestamp(self.with_context(tz=tz), fields.Datetime.now())
        days = [int(d) for d in (self.work_days or "").split(",") if d.strip().isdigit()]
        if now.weekday() not in days:
            return False
        hour = now.hour + now.minute / 60.0
        return self.work_start <= hour <= self.work_end

    def _extract_interactive_id(self, msg):
        interactive = msg.get("interactive") or {}
        if interactive.get("button_reply"):
            return interactive["button_reply"].get("id")
        if interactive.get("list_reply"):
            return interactive["list_reply"].get("id")
        button = msg.get("button") or {}
        return button.get("payload")
