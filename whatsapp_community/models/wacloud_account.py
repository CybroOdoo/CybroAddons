# -*- coding: utf-8 -*-
import hashlib
import hmac
import logging
import secrets

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.tools import SQL

from ..tools import crypto
from ..tools.phone import digits_only
from ..tools.cloud_api import CloudAPI, WaCloudError

_logger = logging.getLogger(__name__)

# model -> (report xmlid, default template body): one draft template per
# document app, created for every new account (header = the report PDF).
DOC_TEMPLATE_SEEDS = {
    "sale.order": ("sale.action_report_saleorder",
                   "Hi {{1}}, your order {{2}} is attached."),
    "account.move": ("account.account_invoices",
                     "Hi {{1}}, invoice {{2}} is attached."),
    "purchase.order": ("purchase.action_report_purchase_order",
                       "Hi {{1}}, our PO {{2}} is attached."),
    "stock.picking": ("stock.action_report_delivery",
                      "Hi {{1}}, delivery {{2}} is on its way."),
}


class WaCloudAccount(models.Model):
    _name = "wacloud.account"
    _description = "WhatsApp Cloud Account"
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one("res.company", required=True,
                                  default=lambda s: s.env.company)
    active = fields.Boolean(default=True)

    phone_number_id = fields.Char("Phone Number ID", required=True)
    waba_id = fields.Char("WhatsApp Business Account ID", required=True)
    display_phone_number = fields.Char()
    graph_api_version = fields.Char(default="v22.0", required=True)
    app_id = fields.Char(
        "Meta App ID",
        help="Needed only to submit templates with an image/document/video "
             "header: Meta requires a sample file uploaded through the app.")

    # secrets: write-only transient field + encrypted storage.
    access_token = fields.Char(store=False,
                                help="Paste the permanent token. Stored encrypted; "
                                     "never shown again after saving.")
    access_token_encrypted = fields.Char(groups="base.group_system")
    app_secret = fields.Char(store=False,
                              help="Paste the Meta app secret. Stored encrypted.")
    app_secret_encrypted = fields.Char(groups="base.group_system")

    webhook_verify_token = fields.Char(readonly=True, copy=False)
    webhook_url = fields.Char(compute="_compute_webhook_url")

    channel_id = fields.Many2one("discuss.channel", copy=False, readonly=True)
    operator_ids = fields.Many2many("res.users", string="Operators")
    bot_id = fields.Many2one("wacloud.bot")
    auto_create_partner = fields.Boolean(default=True)

    # ── CRM Lead Auto-Creation ──────────────────────────────────────────────
    auto_create_lead = fields.Boolean(
        string="Auto-create CRM Lead",
        default=False,
        help="Automatically create a CRM lead when an unknown (new) contact sends their first message."
    )
    lead_salesperson_id = fields.Many2one(
        "res.users",
        string="Default Salesperson",
        help="Assign this salesperson to auto-created WhatsApp leads.",
        domain="[('share', '=', False)]",
    )
    lead_team_id = fields.Many2one(
        "crm.team",
        string="Default Sales Team",
        help="Assign this sales team to auto-created WhatsApp leads.",
    )
    lead_count = fields.Integer(
        string="Leads", compute="_compute_lead_count"
    )

    state = fields.Selection([
        ("not_tested", "Not tested"),
        ("ok", "Connected"),
        ("error", "Error"),
    ], default="not_tested")
    last_test_message = fields.Char(readonly=True)

    _uniq_phone_number_id = models.Constraint(
        "unique(phone_number_id)",
        "This Phone Number ID is already connected to another account.",
    )

    def _compute_lead_count(self):
        if "crm.lead" not in self.env:
            for acc in self:
                acc.lead_count = 0
            return
        data = self.env["crm.lead"].sudo()._read_group(
            [("wacloud_account_id", "in", self.ids)],
            ["wacloud_account_id"],
            ["__count"],
        )
        mapped = {account.id: count for account, count in data}
        for acc in self:
            acc.lead_count = mapped.get(acc.id, 0)

    def _compute_webhook_url(self):
        base = (self.env["ir.config_parameter"].sudo().get_str("web.base.url") or "").rstrip("/")
        for acc in self:
            acc.webhook_url = f"{base}/wacloud/webhook/{acc.id}" if acc.id else False

    # -- secrets handling --------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault("webhook_verify_token", secrets.token_urlsafe(24))
            if vals.get("access_token"):
                vals["access_token_encrypted"] = crypto.encrypt(self.env, vals.pop("access_token"))
            if vals.get("app_secret"):
                vals["app_secret_encrypted"] = crypto.encrypt(self.env, vals.pop("app_secret"))
        recs = super().create(vals_list)
        recs._ensure_channel()
        recs._seed_default_templates()
        return recs

    def _seed_default_templates(self):
        """Draft template per document app (sale, invoice, PO, delivery),
        with the partner name and document number as variables, ready to be
        reviewed and submitted to Meta."""
        Template = self.env["wacloud.template"].sudo()
        IrModel = self.env["ir.model"]
        for acc in self:
            for model_name, (report_xmlid, body) in DOC_TEMPLATE_SEEDS.items():
                report = self.env.ref(report_xmlid, raise_if_not_found=False)
                if model_name not in self.env or not report:
                    continue
                template_name = f"default_{model_name.replace('.', '_')}"
                if Template.search_count([("account_id", "=", acc.id),
                                          ("template_name", "=", template_name)]):
                    continue
                model = IrModel._get(model_name)
                Template.create({
                    "name": f"Default: {model.name}",
                    "template_name": template_name,
                    "account_id": acc.id,
                    "lang_code": "en_US",
                    "category": "utility",
                    "model_id": model.id,
                    "report_id": report.id,
                    "header_type": "document",
                    "body_text": body,
                    "variable_ids": [
                        Command.create({"index": 1, "source": "field",
                                        "field_path": "partner_id.name",
                                        "demo_value": "John"}),
                        Command.create({"index": 2, "source": "field",
                                        "field_path": "name",
                                        "demo_value": "S00001"}),
                    ],
                })

    def write(self, vals):
        vals = dict(vals)
        if vals.get("access_token"):
            vals["access_token_encrypted"] = crypto.encrypt(self.env, vals.pop("access_token"))
        if vals.get("app_secret"):
            vals["app_secret_encrypted"] = crypto.encrypt(self.env, vals.pop("app_secret"))
        old_operators = {acc.id: acc.operator_ids for acc in self} if "operator_ids" in vals else {}
        res = super().write(vals)
        if "operator_ids" in vals:
            conversations = self.env["wacloud.conversation"].sudo().search(
                [("account_id", "in", self.ids), ("channel_id", "!=", False)])
            for acc in self:
                channels = acc.channel_id.sudo() | conversations.filtered(
                    lambda c: c.account_id == acc).channel_id
                removed = old_operators[acc.id] - acc.operator_ids
                for channel in channels:
                    if acc.operator_ids:
                        channel._add_members(users=acc.operator_ids)
                    if removed:
                        channel.channel_member_ids.filtered(
                            lambda m: m.partner_id in removed.partner_id).unlink()
        return res

    def _get_token(self):
        self.ensure_one()
        return crypto.decrypt(self.env, self.sudo().access_token_encrypted)

    def _get_client(self):
        self.ensure_one()
        return CloudAPI(self._get_token(), self.phone_number_id, self.graph_api_version)

    # -- webhook helpers -----------------------------------------------------
    def _verify_signature(self, raw_body, header):
        self.ensure_one()
        secret = crypto.decrypt(self.env, self.sudo().app_secret_encrypted)
        if not secret or not header.startswith("sha256="):
            return False
        expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, header.split("sha256=", 1)[1])

    # -- actions ---------------------------------------------------------
    def action_view_leads(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("WhatsApp Leads"),
            "res_model": "crm.lead",
            "view_mode": "list,form",
            "domain": [("wacloud_account_id", "=", self.id)],
            "context": {"default_wacloud_account_id": self.id},
        }

    def action_test_connection(self):
        # stores the result on the account: refuse read-only users before
        # calling Meta (the call itself is not access-checked)
        self.check_access("write")
        for acc in self:
            try:
                prof = acc._get_client().get_phone_profile()
                acc.display_phone_number = prof.get("display_phone_number")
                acc.state = "ok"
                label = (prof.get("verified_name") or prof.get("display_phone_number")
                         or acc.phone_number_id)
                acc.last_test_message = self.env._("Connected: %s", label)
            except WaCloudError as e:
                acc.state = "error"
                acc.last_test_message = str(e)

    def _ensure_channel(self):
        Channel = self.env["discuss.channel"].sudo()
        group = self.env.ref("whatsapp_community.whatsapp_community_group_user")
        for acc in self.filtered(lambda a: not a.channel_id):
            acc.channel_id = Channel.create({
                "name": f"WhatsApp: {acc.name}",
                "channel_type": "channel",
                "group_public_id": group.id,
                "wacloud_account_id": acc.id,
            })
            if acc.operator_ids:
                acc.channel_id._add_members(users=acc.operator_ids)

    # -- webhook processing (called from controller) --------------------
    def _process_webhook(self, payload):
        """Process every event of a webhook delivery. Each event runs in its
        own savepoint: a failing event is logged and rolled back alone, and
        the controller still acknowledges the delivery (Meta would otherwise
        redeliver the whole batch, events already processed included)."""
        self.ensure_one()
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                field = change.get("field")
                value = change.get("value", {})
                events = []
                if field == "messages":
                    events += [(self._handle_status, (status,))
                               for status in value.get("statuses", [])]
                    events += [(self._handle_inbound, (msg, value.get("contacts", [])))
                               for msg in value.get("messages", [])]
                elif field == "message_template_status_update":
                    events.append((self.env["wacloud.template"].sudo()._handle_status_update,
                                   (self, value)))
                for handler, args in events:
                    try:
                        with self.env.cr.savepoint():
                            handler(*args)
                    except Exception:
                        _logger.exception("wacloud: failed to process %s event for account %s",
                                          field, self.id)

    def _handle_status(self, status):
        Msg = self.env["wacloud.message"].sudo()
        rec = Msg.search([("wa_message_id", "=", status.get("id"))], limit=1)
        if rec:
            rec._apply_status(status)
            conv = self.env["wacloud.conversation"].sudo().search([
                ("account_id", "=", rec.account_id.id),
                ("phone_number", "=", rec.phone_number),
            ], limit=1)
            if conv:
                rec._notify_bus(conv)

    def _handle_inbound(self, msg, contacts):
        self.ensure_one()
        Msg = self.env["wacloud.message"].sudo()
        if Msg.search_count([("wa_message_id", "=", msg.get("id"))]):
            return  # Meta retries webhooks: dedupe on wamid
        sender = digits_only(msg.get("from"))
        is_new_contact = bool(sender) and not self._find_partner(sender)
        partner = self._match_partner(sender, contacts)
        conv = self.env["wacloud.conversation"].sudo()._touch(self, partner, sender)
        record = Msg._store_inbound(self, partner, msg, channel=conv.channel_id)
        record._post_to_inbox()
        record._notify_bus(conv)
        if self.bot_id:
            self.bot_id.sudo()._process_inbound(self, partner, msg, record)
        # ── CRM Lead auto-creation ──────────────────────────────────────────
        if self.auto_create_lead and is_new_contact and partner:
            self.sudo()._create_whatsapp_lead(partner, msg, conv)


    def _find_partner(self, number):
        """Partner whose phone has the same digits as ``number`` ignoring
        formatting ("+91 98765-43210" matches "919876543210"); failing an
        exact match, one with the same last 9 digits (phones stored in local
        format). Restricted to partners shared or of the account's company.

        sudo: the webhook runs as the public user; partners are only matched,
        never exposed."""
        self.ensure_one()
        Partner = self.env["res.partner"].sudo()
        full = digits_only(number)
        tail = full[-9:]
        if len(tail) < 7:
            return Partner.browse()
        # the ORM cannot compare digits-only phones: ORM query (active and
        # company filters) plus one SQL condition on the normalized phone
        query = Partner._search([("phone", "!=", False),
                                 ("company_id", "in", [False, self.company_id.id])])
        partner_t = query.table
        digits = SQL("regexp_replace(%s, '[^0-9]', '', 'g')", partner_t.phone)
        query.add_where(SQL("%s LIKE %s", digits, "%" + tail))
        query.order = SQL("(%s = %s) DESC, %s", digits, full, partner_t.id)
        query.limit = 1
        rows = self.env.execute_query(query.select())
        return Partner.browse(rows[0][0]) if rows else Partner.browse()

    def _match_partner(self, number, contacts):
        Partner = self.env["res.partner"].sudo()
        if not number:
            return Partner.browse()
        p = self._find_partner(number)
        if not p and self.auto_create_partner:
            name = number
            for c in contacts:
                if c.get("wa_id") == number:
                    name = (c.get("profile") or {}).get("name") or number
            p = Partner.create({"name": name, "phone": f"+{number}"})
        return p

    def _create_whatsapp_lead(self, partner, msg, conv):
        """Create a CRM lead for a first-time WhatsApp contact."""
        if "crm.lead" not in self.env:
            return
        existing = self.env["crm.lead"].sudo().search([
            ("wacloud_account_id", "=", self.id),
            ("partner_id", "=", partner.id),
        ], limit=1)
        if existing:
            return
        body_text = ""
        mtype = msg.get("type", "text")
        if mtype == "text":
            body_text = (msg.get("text") or {}).get("body", "")
        else:
            body_text = f"[{mtype} message received]"
        lead_name = f"WhatsApp Enquiry — {partner.name}"
        vals = {
            "name": lead_name,
            "partner_id": partner.id,
            "phone": partner.phone or "",
            "type": "lead",
            "description": Markup(
                "<p><b>Source:</b> WhatsApp</p><p><b>First message:</b> %s</p>"
            ) % body_text,
            "wacloud_account_id": self.id,
            "wacloud_conv_id": conv.id,
        }
        if self.lead_salesperson_id:
            vals["user_id"] = self.lead_salesperson_id.id
        if self.lead_team_id:
            vals["team_id"] = self.lead_team_id.id
        lead = self.env["crm.lead"].sudo().create(vals)
        lead.message_post(
            body=Markup(
                "<b>\U0001f4f1 WhatsApp Lead</b><br/>Phone: %s<br/>Message: %s"
            ) % (partner.phone or "", body_text),
            subtype_xmlid="mail.mt_note",
        )
        _logger.info("wacloud: created CRM lead id=%s for partner %s from %s",
                     lead.id, partner.name, self.name)


