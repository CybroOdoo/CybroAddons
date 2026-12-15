# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

from ..tools.phone import partner_number


class WaCloudSendWizard(models.TransientModel):
    _name = "wacloud.send.wizard"
    _description = "Send WhatsApp Message"

    res_model = fields.Char()
    res_id = fields.Integer()
    account_id = fields.Many2one("wacloud.account", required=True,
                                  default=lambda s: s._default_account())
    partner_id = fields.Many2one("res.partner")
    number = fields.Char(compute="_compute_number", store=True, readonly=False)
    window_open = fields.Boolean(compute="_compute_window")
    mode = fields.Selection([("freeform", "Free text"), ("template", "Template")],
                            compute="_compute_mode", store=True, readonly=False)
    template_id = fields.Many2one("wacloud.template",
                                   domain="[('meta_status', '=', 'approved')]")
    body = fields.Text()
    attach_report = fields.Boolean(default=True)
    attachment_ids = fields.Many2many("ir.attachment")

    def _default_account(self):
        company = self.env.company
        if company.wacloud_default_account_id:
            return company.wacloud_default_account_id
        return self.env["wacloud.account"].search(
            [("company_id", "=", company.id), ("state", "=", "ok")], limit=1)

    @api.depends("partner_id", "account_id")
    def _compute_number(self):
        for w in self:
            w.number = partner_number(w.partner_id, w.account_id.company_id) if w.partner_id else False

    @api.depends("account_id", "number")
    def _compute_window(self):
        for w in self:
            w.window_open = bool(w.account_id and w.number and
                                  self.env["wacloud.conversation"]._is_window_open_for(w.account_id, w.number))

    @api.depends("window_open")
    def _compute_mode(self):
        for w in self:
            w.mode = "freeform" if w.window_open else "template"

    def action_send(self):
        self.ensure_one()
        if not self.window_open and not self.template_id:
            raise UserError(self.env._("The 24-hour window is closed for this contact — "
                                       "choose an approved template."))
        if not self.number:
            raise UserError(self.env._("This contact has no phone number."))
        self.number = "".join(c for c in self.number if c.isdigit())

        record = (
            self.env[self.res_model].browse(self.res_id)
            if self.res_model and self.res_id and self.res_model in self.env
            else None
        )
        if record is not None:
            record.check_access("read")
        attachments = self.attachment_ids
        if self.attach_report and self.template_id and self.template_id.report_id and record:
            attachments |= self.template_id._render_report_attachment(record)

        self.env["wacloud.message"]._send_outbound(
            self.account_id, self.partner_id, self.number,
            body=self.body, template=self.template_id or None,
            record=record, attachments=attachments)

        if record is not None:
            record.message_post(
                body=self.env._("WhatsApp sent: %s", self.body or self.template_id.name))
        return {"type": "ir.actions.act_window_close"}
