# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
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
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

# starter steps of a new plan:
# (days overdue, name, email, letter, task, invoice PDFs)
STARTER_STEPS = (
    (7, "Friendly reminder", True, False, False, False),
    (21, "Second reminder", True, True, False, True),
    (45, "Final notice", True, True, True, True),
)


class Followup(models.Model):
    """Reminder plan of a company: its steps. One plan per company is the
    default; a customer can follow another plan of the company."""
    _name = 'account.followup'
    _description = 'Follow-up'
    _order = 'company_id, is_default_plan desc, name'

    name = fields.Char(string="Follow-up", required=True, translate=True,
                       default=lambda self: _("Standard reminders"))
    is_default_plan = fields.Boolean(
        string="Default Follow-up",
        help="Followed by the customers of the company that have no follow-up of "
             "their own.")
    followup_line_ids = fields.One2many('followup.line', 'followup_id',
                                        string="Follow-up Levels", copy=True)
    company_id = fields.Many2one('res.company', string="Company", required=True,
                                 default=lambda self: self.env.company)
    daily_sending = fields.Boolean(
        string="Daily Sending", default=True,
        help="The scheduled action sends the due levels of this follow-up every "
             "day. Turn it off to send the reminders only by hand.")

    @api.constrains('is_default_plan', 'company_id')
    def _check_one_default(self):
        for company in self.filtered('is_default_plan').company_id:
            defaults = self.search([('company_id', '=', company.id), ('is_default_plan', '=', True)])
            if len(defaults) > 1:
                raise ValidationError(_("%s already has a default follow-up: %s.",
                                        company.name, ', '.join(defaults.mapped('name'))))

    @api.model
    def _default_plan(self, company):
        return self.sudo().search([('company_id', '=', company.id), ('is_default_plan', '=', True)], limit=1) \
            or self.sudo().search([('company_id', '=', company.id)], limit=1)

    @api.model
    def _ensure_followup_plans(self, companies=None):
        """Every company gets a reminder plan: the starter steps for a
        company without any, a default for a company without one. Also
        carries the per-customer level of earlier versions over to the
        overdue invoices (idempotent; run on install / upgrade and for new
        companies)."""
        Plan = self.sudo()
        for company in companies or self.env['res.company'].sudo().search([]):
            plans = Plan.search([('company_id', '=', company.id)])
            if not plans:
                Plan.create({
                    'company_id': company.id, 'is_default_plan': True,
                    'followup_line_ids': [fields.Command.create({
                        'delay': delay, 'name': name, 'send_email': email,
                        'print_letter': letter, 'creates_task': task,
                        'include_invoice_pdfs': pdfs,
                    }) for delay, name, email, letter, task, pdfs in STARTER_STEPS],
                })
            elif not plans.filtered('is_default_plan'):
                plans[:1].is_default_plan = True
            for plan in plans:
                plan._replace_shipped_level()
        self.env['res.partner']._carry_over_partner_levels()
        return True

    def _replace_shipped_level(self):
        """Upgrade from 20.0.2.1.0 or earlier: a follow-up that still holds
        only the single level the module used to ship ("Reminder", 5 days,
        email and letter), untouched, gets the starter levels. That level
        becomes the first one, so the invoices that reached it keep it.
        Anything edited by the user is left alone."""
        self.ensure_one()
        line = self.followup_line_ids
        if len(line) != 1 or line.with_context(lang='en_US').name != 'Reminder' \
                or line.delay != 5 or not (line.send_email and line.print_letter) \
                or line.creates_task or line.email_template_id \
                or line.include_invoice_pdfs or line.include_letter:
            return False
        first, *others = STARTER_STEPS

        def values(step):
            delay, name, email, letter, task, pdfs = step
            return {'delay': delay, 'name': name, 'send_email': email, 'print_letter': letter,
                    'creates_task': task, 'include_invoice_pdfs': pdfs}

        line.write(values(first))
        self.write({'followup_line_ids': [fields.Command.create(values(step)) for step in others]})
        return True
