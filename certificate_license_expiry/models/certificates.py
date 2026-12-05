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
from random import randint

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class Certificates(models.Model):
    """Manage customer certificates and expiry lifecycle."""

    _name = 'certificate.certificate'
    _description = "Certificates"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    state = fields.Selection(
        selection=[
            ('new', 'New'),
            ('active', 'Active'),
            ('expired_soon', 'Expiring Soon'),
            ('expired', 'Expired'),
        ],
        default='new',
        help="States of certificate.",
    )
    name = fields.Char(required=True, help="Name of certificate.")
    certificate_number = fields.Char(
        readonly=True,
        copy=False,
        default='New',
        help="Sequence number.",
    )
    customer_id = fields.Many2one(
        'res.partner',
        required=True,
        help="Name of the customer.",
    )
    certificates_types_id = fields.Many2one(
        'certificate.type',
        required=True,
        help="Type of the certificate.",
    )
    start_date = fields.Date(
        required=True,
        default=fields.Date.context_today,
        help="Certificate start date.",
    )
    expire_date = fields.Date(help="Certificate expiry date.")
    issued_company_id = fields.Many2one(
        'res.company',
        string="Issued By",
        required=True,
        help="Company that issued the certificate.",
    )
    certificates_tags_ids = fields.Many2many(
        'certificate.tag',
        string="Tags",
        help="Tags of the certificate.",
    )
    project_id = fields.Many2one(
        'project.project',
        required=True,
        help="Project corresponding to the certificate.",
    )
    task_id = fields.Many2one(
        'project.task',
        domain="[('project_id', '=', project_id)]",
        required=True,
        help="Task corresponding to the certificate.",
    )
    product_id = fields.Many2one(
        'product.product',
        required=True,
        help="Product corresponding to the certificate.",
    )
    user_id = fields.Many2one(
        'res.users',
        string="Responsible Person",
        required=True,
        default=lambda self: self.env.user,
        help="Responsible user of the certificate.",
    )
    company_id = fields.Many2one(
        'res.company',
        default=lambda self: self.env.company,
        readonly=True,
        help="Company corresponding to the certificate.",
    )
    expire_remainder_day = fields.Integer(
        string="Expiry Reminder Day",
        help="Number of days before expiry to mark the certificate as expiring soon.",
    )
    login_user_id = fields.Many2one(
        'res.users',
        default=lambda self: self.env.user,
        readonly=True,
        help="ID of the logged-in user.",
    )
    internal_notes = fields.Text(help="Internal notes of the certificate.")
    description = fields.Text(
        required=True,
        help="Description of the certificate.",
    )
    achievements = fields.Text(help="Achievements in the certificate.")
    has_expired = fields.Boolean(
        string="Expired Certificate",
        help="Becomes True if the certificate has expired.",
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Generate certificate sequence numbers on creation."""
        copied_vals_list = []
        for vals in vals_list:
            vals_copy = dict(vals)
            if vals_copy.get('certificate_number', 'New') == 'New':
                vals_copy['certificate_number'] = (
                    self.env['ir.sequence'].next_by_code('certificates') or 'New'
                )
            copied_vals_list.append(vals_copy)
        return super().create(copied_vals_list)

    @api.constrains('start_date', 'expire_date')
    def _constrains_certificate_start_date_expire_date(self):
        """Validate certificate start_date and expire_date."""
        for rec in self:
            if rec.start_date and rec.expire_date:
                today = fields.Date.context_today(rec)
                if rec.start_date > rec.expire_date or today > rec.expire_date:
                    raise ValidationError(
                        rec.env._("Expiry date cannot be earlier than the start date or today."),
                    )

    def action_active_certificate(self):
        """Set certificate state to active."""
        self.write({'state': 'active'})

    def action_view_active_certificates(self):
        """Return the list view window action for active certificates."""
        return {
            'name': self.env._('Active Certificates'),
            'view_mode': 'list,form',
            'res_model': 'certificate.certificate',
            'type': 'ir.actions.act_window',
            'domain': [('state', '=', 'active')],
            'context': {'create': False},
        }

    def certificate_expiry_action(self):
        """Mark expiring or expired certificates and send expiry alerts."""
        certificates = self.env['certificate.certificate'].search([
            ('has_expired', '=', False),
            ('expire_date', '!=', False),
        ])
        today = fields.Date.context_today(self)
        template = self.env.ref(
            'certificate_license_expiry.email_template_certificate',
            raise_if_not_found=False,
        )
        for rec in certificates:
            if not rec.expire_date:
                continue
            remainder_days = rec.expire_remainder_day or 0
            if (
                remainder_days > 0
                and today >= fields.Date.subtract(rec.expire_date, days=remainder_days)
                and rec.state not in ('expired_soon', 'expired')
            ):
                rec.write({'state': 'expired_soon'})
            if today >= rec.expire_date and rec.state != 'expired':
                rec.write({
                    'state': 'expired',
                    'has_expired': True,
                })
                if rec.customer_id.email and template:
                    email_values = {
                        'email_cc': False,
                        'auto_delete': True,
                        'recipient_ids': [],
                        'partner_ids': [],
                        'scheduled_date': False,
                        'email_to': rec.customer_id.email,
                    }
                    template.send_mail(
                        rec.id,
                        force_send=True,
                        email_values=email_values,
                    )

    def action_create_certificate_pdf_report(self):
        """Generate the PDF report action with certificate data."""
        self.ensure_one()
        data = {
            'record_name': self.name,
            'record_certificate_number': self.certificate_number,
            'record_customer_name': self.customer_id.name,
            'record_certificate_type': self.certificates_types_id.certificate_type,
            'record_start_date': self.start_date,
            'record_expire_date': self.expire_date,
            'record_issued_by': self.issued_company_id.name,
            'record_project': self.project_id.name,
            'record_task': self.task_id.name,
            'record_user': self.user_id.name,
            'record_company': self.company_id.name,
            'record_internal_notes': self.internal_notes,
            'record_description': self.description,
            'record_achievements': self.achievements,
            'record_expire_remainder_day': self.expire_remainder_day,
            'record_product': self.product_id.name,
            'record_state': self.state,
        }
        return self.env.ref(
            'certificate_license_expiry.action_certificate_report',
        ).report_action(None, data=data)


class CertificatesType(models.Model):
    """Certificate type classification."""

    _name = 'certificate.type'
    _description = "Certificates Type"
    _rec_name = 'certificate_type'

    certificate_type = fields.Char(required=True, help="Type of certificate.")
    _certificate_type_unique = models.Constraint(
        'unique (certificate_type)',
        "Already existing certificate type!",
    )


class CertificateTags(models.Model):
    """Tags for categorizing certificates."""

    _name = 'certificate.tag'
    _description = "Certificate Tag"
    _rec_name = 'certificates_tags'

    def _get_default_color(self):
        """Return a random color index for the tag."""
        return randint(1, 11)

    certificates_tags = fields.Char(
        string="Certificate Tag",
        required=True,
        help="Tags of certificate.",
    )
    _certificate_tag_unique = models.Constraint(
        'unique (certificates_tags)',
        "Already existing certificate tag!",
    )
    color = fields.Integer(
        default=lambda self: self._get_default_color(),
        help="Color of tags.",
    )
