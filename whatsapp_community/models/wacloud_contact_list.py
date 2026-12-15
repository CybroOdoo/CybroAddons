# -*- coding: utf-8 -*-
from odoo import api, fields, models


class WaCloudContactList(models.Model):
    _name = "wacloud.contact.list"
    _description = "WhatsApp Contact List"
    _order = "name"

    name = fields.Char(required=True)
    description = fields.Text(help="Optional note about this list (e.g. 'Mega Sale August 2026')")
    partner_ids = fields.Many2many(
        "res.partner",
        "wacloud_contact_list_partner_rel",
        "list_id", "partner_id",
        string="Contacts",
    )
    count = fields.Integer(
        compute="_compute_count", string="# Contacts", store=True
    )
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", default=lambda s: s.env.company,
        help="Leave empty to share the list between companies.")

    @api.depends("partner_ids")
    def _compute_count(self):
        for rec in self:
            rec.count = len(rec.partner_ids)

    def action_view_contacts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "res.partner",
            "view_mode": "list,form",
            "domain": [("id", "in", self.partner_ids.ids)],
        }
