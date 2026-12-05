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
from odoo import fields, models


class ResPartner(models.Model):
    """Extend partners with certificate and license counts and actions."""

    _inherit = 'res.partner'

    certificate_count = fields.Integer(
        compute='_compute_total_certificates_count',
        groups="certificate_license_expiry.certificates_license_expiry_group_customer",
        help="Count of certificates.",
    )
    license_count = fields.Integer(
        compute='_compute_total_license_count',
        groups="certificate_license_expiry.certificates_license_expiry_group_customer",
        help="Count of licenses.",
    )

    def _compute_total_certificates_count(self):
        """Compute total certificates count for each partner."""
        if not self.env.user.has_group(
            'certificate_license_expiry.certificates_license_expiry_group_customer',
        ):
            return
        for partner in self:
            partner.certificate_count = self.env['certificate.certificate'].sudo().search_count([
                ('customer_id', '=', partner.id),
            ])

    def _compute_total_license_count(self):
        """Compute total licenses count for each partner."""
        if not self.env.user.has_group(
            'certificate_license_expiry.certificates_license_expiry_group_customer',
        ):
            return
        for partner in self:
            partner.license_count = self.env['certificate.license'].sudo().search_count([
                ('customer_id', '=', partner.id),
            ])

    def action_show_certificates(self):
        """Open partner certificates in list and form views."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Certificates'),
            'view_mode': 'list,form',
            'res_model': 'certificate.certificate',
            'domain': [('customer_id', '=', self.id)],
            'context': {'create': False},
        }

    def action_show_license(self):
        """Open partner licenses in list and form views."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Licenses'),
            'view_mode': 'list,form',
            'res_model': 'certificate.license',
            'domain': [('customer_id', '=', self.id)],
            'context': {'create': False},
        }
