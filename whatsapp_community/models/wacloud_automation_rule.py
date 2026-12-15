# -*- coding: utf-8 -*-
import logging
import re

from odoo import api, fields, models

from ..tools.phone import partner_number

_logger = logging.getLogger(__name__)


class WaCloudAutomationRule(models.Model):
    _name = "wacloud.automation.rule"
    _description = "WhatsApp Automated Trigger Rule"
    _check_company_auto = True
    _order = "sequence, id"

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    account_id = fields.Many2one(
        "wacloud.account", required=True,
        help="WhatsApp Cloud API Account used to send automated messages.",
    )
    company_id = fields.Many2one(related="account_id.company_id", store=True)
    trigger_type = fields.Selection([
        ("sale_order_confirm", "Sale Order Confirmation"),
        ("invoice_post",        "Invoice Generated / Posted"),
        ("delivery_done",       "Delivery Order Validated"),
        ("purchase_confirm",    "Purchase Order Confirmation"),
    ], string="Trigger Event", required=True)

    mode = fields.Selection([
        ("freeform", "Free-form Message"),
        ("template", "Approved Template"),
    ], default="template", required=True,
        help="Free-form messages are only delivered while the customer's 24h "
             "window is open (they wrote to you in the last 24 hours); otherwise "
             "the rule is skipped. Use an approved template to always reach them.")

    body = fields.Text(
        string="Message Body",
        help="Use {{object.name}}, {{object.partner_id.name}}, {{object.amount_total}}, etc. to dynamically insert record values."
    )
    template_id = fields.Many2one(
        "wacloud.template", check_company=True,
        domain="[('meta_status', '=', 'approved')]",
        help="Approved WhatsApp template to send."
    )
    attach_document = fields.Boolean(
        string="Attach PDF Document", default=True,
        help="If checked, automatically renders and attaches the corresponding PDF report (Quotation, Invoice, Delivery Slip, or Purchase Order)."
    )

    # ── Placeholder Renderer ──────────────────────────────────────────────────
    def _render_body(self, record):
        """Replace {{object.attr.path}} placeholders in body text dynamically."""
        self.ensure_one()
        if not self.body:
            return ""

        def _get_val(match):
            expr = match.group(1).strip()  # e.g. "object.partner_id.name"
            parts = expr.split(".")
            if parts[0] == "object":
                obj = record
                for p in parts[1:]:
                    if p.startswith("_") or not hasattr(obj, "_fields") or p not in obj._fields:
                        return ""
                    obj = obj[p]
                    if obj is False or obj is None:
                        return ""
                if isinstance(obj, models.BaseModel):
                    return ", ".join(obj.mapped("display_name")) if obj else ""
                return str(obj)
            return match.group(0)

        return re.sub(r"\{\{\s*(object\.[a-zA-Z0-9_.]+)\s*\}\}", _get_val, self.body)

    # ── PDF Generator ─────────────────────────────────────────────────────────
    def _get_pdf_attachment(self, record):
        """Render standard Odoo Qweb PDF report for the given record."""
        report_xml_ids = {
            "sale.order":     ["sale.action_report_saleorder", "sale.report_saleorder"],
            "account.move":   ["account.account_invoices", "account.account_invoices_without_payment"],
            "stock.picking":  ["stock.action_report_delivery"],
            "purchase.order": ["purchase.action_report_purchase_order"],
        }
        xml_ids = report_xml_ids.get(record._name, [])
        if not xml_ids:
            return None

        report_service = self.env["ir.actions.report"].sudo()
        pdf_content = None

        for xml_id in xml_ids:
            try:
                report = self.env.ref(xml_id, raise_if_not_found=False)
                if report:
                    res = report_service._render_qweb_pdf(xml_id, res_ids=[record.id])
                    if res and res[0]:
                        pdf_content = res[0]
                        break
            except Exception as e:
                _logger.warning("WhatsApp automation: failed rendering PDF %s for %s: %s", xml_id, record.display_name, e)

        if not pdf_content:
            return None

        clean_name = re.sub(r"[^\w\.-]", "_", record.name or "document")
        filename = f"{clean_name}.pdf"
        return self.env["ir.attachment"].sudo().create({
            "name": filename,
            "raw": pdf_content,
            "res_model": record._name,
            "res_id": record.id,
            "mimetype": "application/pdf",
        })



    # ── Dispatcher ────────────────────────────────────────────────────────────
    @api.model
    def _trigger_automated_message(self, trigger_type, records):
        """Queue one message per matching rule for each of ``records`` (sent
        to their ``partner_id``). Called by the document overrides; rules are
        looked up once for the whole batch."""
        rules = self.search([("trigger_type", "=", trigger_type)])
        if not rules or not records:
            return
        WaMsg = self.env["wacloud.message"].sudo()
        Conversation = self.env["wacloud.conversation"].sudo()
        queued = False
        for record in records:
            partner = record.partner_id
            if not partner.phone:
                _logger.info("WhatsApp automation [%s]: skipped %s - no customer phone number",
                             trigger_type, record.display_name)
                continue
            for rule in rules.filtered(
                    lambda r: r.company_id == record.company_id or not record.company_id):
                clean_phone = partner_number(partner, rule.account_id.company_id)
                if not clean_phone:
                    continue
                if (rule.mode == "freeform"
                        and not Conversation._is_window_open_for(rule.account_id, clean_phone)):
                    _logger.info("WhatsApp automation [%s]: rule %s skipped for %s - 24h "
                                 "window closed, free-form messages would be refused by Meta",
                                 trigger_type, rule.id, record.display_name)
                    continue
                # Queue only: rendering the PDF and calling Meta happen in the
                # queue cron after this transaction commits — confirming 100
                # invoices stays fast, and a rolled-back confirmation sends nothing.
                WaMsg._prepare_outbound(
                    rule.account_id,
                    partner,
                    clean_phone,
                    body=rule._render_body(record) if rule.mode == "freeform" else None,
                    template=rule.template_id if rule.mode == "template" else None,
                    record=record,
                    automation_rule=rule,
                )
                queued = True
        if queued:
            self.env.ref("whatsapp_community.ir_cron_wacloud_send_queued").sudo()._trigger()
