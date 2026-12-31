# -*- coding: utf-8 -*-
###################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#     Author:Swaraj R(<https://www.cybrosys.com>)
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
from collections import defaultdict
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html_escape


class MailActivity(models.Model):
    """This class is used to inherit the mail.activity model"""
    _inherit = "mail.activity"

    state = fields.Selection(
        selection_add=[("cancel", "Cancelled")],
        compute="_compute_state", store=True,
        help="state for the activity")
    active = fields.Boolean("Active", default=True,
                            help="The record make Active")
    activity_tag_ids = fields.Many2many(
        "activity.tag", string="Activity Tags",
        help="Activity Tags")
    chaining_type = fields.Selection(
        [("suggest", "Suggest Next Activity"),
         ("trigger", "Trigger Next Activity")],
        string="Chaining Type", compute="_compute_chaining_type",
        help="Whether the next activity is suggested or triggered "
             "automatically when this activity is done")

    previous_activity_type_id = fields.Many2one(
        "mail.activity.type", string="Previous Activity Type",
        readonly=True, help="Type of the activity this one follows")
    recommended_activity_type_ids = fields.Many2many(
        "mail.activity.type", string="Recommended Activity Types",
        compute="_compute_recommended_activity_type_ids")
    has_recommended_activities = fields.Boolean(
        "Next activities available",
        compute="_compute_recommended_activity_type_ids")
    recommended_activity_type_id = fields.Many2one(
        "mail.activity.type", string="Recommended Activity Type")

    @api.depends("previous_activity_type_id")
    def _compute_recommended_activity_type_ids(self):
        """Activity types suggested after the previous activity type."""
        for activity in self:
            previous = activity.previous_activity_type_id
            if previous and "suggested_next_type_ids" in previous._fields:
                types = previous.suggested_next_type_ids
            else:
                types = self.env["mail.activity.type"]
            activity.recommended_activity_type_ids = types
            activity.has_recommended_activities = bool(types)

    @api.onchange("recommended_activity_type_id")
    def _onchange_recommended_activity_type_id(self):
        """Use the chosen recommended activity type"""
        if self.recommended_activity_type_id:
            self.activity_type_id = self.recommended_activity_type_id

    @api.depends("activity_type_id")
    def _compute_chaining_type(self):
        """mail.activity no longer provides chaining_type in Odoo 20; derive
        it from the activity type."""
        for activity in self:
            activity_type = activity.activity_type_id
            if "chaining_type" in activity_type._fields:
                activity.chaining_type = activity_type.chaining_type or "suggest"
            elif ("triggered_next_type_id" in activity_type._fields
                  and activity_type.triggered_next_type_id):
                activity.chaining_type = "trigger"
            else:
                activity.chaining_type = "suggest"

    def action_mail_on_due_date(self):
        """This function is used to send mails on due date"""
        activity_email = self.env["mail.activity"].search([])
        ICP = self.env["ir.config_parameter"].sudo()
        param_due = ICP.search([("key", "=", "notify_on_due_date")], limit=1)
        notification_on_date = param_due.value if param_due else False
        param_expiry = ICP.search([("key", "=", "notify_on_expiry")], limit=1)
        notification_on_expiry = param_expiry.value if param_expiry else False
        today = fields.Date.today()
        for rec in activity_email:
            if notification_on_expiry and rec.date_deadline < today:
                self.env["mail.mail"].sudo().create(
                    {
                        "email_from": self.env.company.email,
                        "author_id": self.env.user.partner_id.id,
                        "body_html": "Hello <br> You missed the %s activity for the document %s </br>"
                                     % (html_escape(rec.activity_type_id.name or ''),
                                        html_escape(rec.res_name or '')),
                        "subject": "%s Activity missed" % rec.activity_type_id.name,
                        "email_to": rec.user_id.email,
                    }
                ).send(auto_commit=False)
            if notification_on_date and rec.date_deadline == today:
                self.env["mail.mail"].sudo().create(
                    {
                        "email_from": self.env.company.email,
                        "author_id": self.env.user.partner_id.id,
                        "body_html": "Hello <br> Today is your %s activity for the document %s </br>"
                                     % (html_escape(rec.activity_type_id.name or ''),
                                        html_escape(rec.res_name or '')),
                        "subject": "Today %s Activity" % rec.activity_type_id.name,
                        "email_to": rec.user_id.email,
                    }
                ).send(auto_commit=False)

    def action_activity_cancel(self):
        """cancel activity"""
        for rec in self:
            if rec.state == "cancel":
                raise UserError(self.env._("You Cant Cancelled this activity %s") % rec.res_name)
            else:
                rec.action_cancel()

    def action_activity_done(self):
        """done activity"""
        for rec in self:
            if rec.state == "done":
                raise UserError(self.env._("You Cant Cancelled this activity %s") % rec.res_name)
            else:
                rec._action_done()
    @api.model
    def get_activity_count(self):
        """get the activity count details"""
        activity = self.env["mail.activity"]
        return {
            "len_all": len(activity.search([])),
            "len_overdue": len(activity.search([("state", "=", "overdue")])),
            "len_planned": len(activity.search([("state", "=", "planned")])),
            "len_today": len(activity.search([("state", "=", "today")])),
            "len_done": len(activity.search([("state", "=", "done"), ("active", "=", False)])),
            "len_cancel": len(activity.search([("state", "=", "cancel")])),
        }

    def get_activity(self, id):
        """Function for to get the activity"""
        return {"model": self.env["mail.activity"].search([("id", "=", id)]).res_model,
                "res_id": self.env["mail.activity"].search([("id", "=", id)]).res_id}

    def _action_done(self, feedback=False, attachment_ids=None):
        """action done function: rewrite the function"""
        messages = self.env["mail.message"]
        next_activities_values = []
        attachments = self.env["ir.attachment"].search_read(
            [("res_model", "=", self._name), ("res_id", "in", self.ids)],
            ["id", "res_id"])
        activity_attachments = defaultdict(list)
        for attachment in attachments:
            activity_id = attachment["res_id"]
            activity_attachments[activity_id].append(attachment["id"])
        for activity in self:
            if activity.chaining_type == "trigger":
                vals = activity.with_context(
                    activity_previous_deadline=activity.date_deadline
                )._prepare_next_activity_values()
                vals.setdefault("previous_activity_type_id",
                                activity.activity_type_id.id)
                next_activities_values.append(vals)
            if activity.res_model:
                records_sudo = self.env[activity.res_model].browse(activity.res_id)
                records_sudo.message_post_with_source(
                    "mail.message_activity_done",
                    attachment_ids=attachment_ids,
                    author_id=self.env.user.partner_id.id,
                    render_values={
                        "activity": activity,
                        "feedback": feedback,
                        "display_assignee": activity.user_id != self.env.user,
                    },
                    mail_activity_type_id=activity.activity_type_id.id,
                    subtype_xmlid='mail.mt_activities',
                )
            if activity.res_model:
                activity_message = records_sudo.message_ids[0]
                message_attachments = self.env["ir.attachment"].browse(
                    activity_attachments[activity.id]
                )
                if message_attachments:
                    message_attachments.write(
                        {
                            "res_id": activity_message.id,
                            "res_model": activity_message._name,
                        }
                    )
                    activity_message.attachment_ids = message_attachments
                messages += activity_message

        next_activities = self.env['mail.activity']
        if next_activities_values:
            next_activities = self.env['mail.activity'].create(
                next_activities_values)
        for rec in self:
            rec.state = "done"
            rec.active = False
        return messages, next_activities

    def action_cancel(self):
        """cancel activities"""
        self.state = "cancel"
