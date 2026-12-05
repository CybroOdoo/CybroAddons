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
from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers import portal


class MyCertificates(http.Controller):
    """Portal controller for customer certificate list and form views."""

    def _get_tickets_domain(self):
        """Return domain restricted to the logged-in customer's partner."""
        return [('customer_id', '=', request.env.user.partner_id.id)]

    @http.route(['/my/certificates'], type='http', auth="user", website=True)
    def get_my_certificates(self):
        """Render the logged-in customer's certificates portal list."""
        domain = self._get_tickets_domain()
        certificates = request.env['certificate.certificate'].sudo().search(domain)
        values = {
            'certificates': certificates,
            'page_name': 'certificate',
        }
        return request.render(
            "certificate_license_expiry.portal_my_certificates",
            values,
        )

    @http.route(
        ['/my/certificates/form/<int:cer_id>'],
        type='http',
        auth="user",
        website=True,
    )
    def get_my_certificates_form(self, cer_id):
        """Render the portal detail view for a single customer certificate."""
        certificate = request.env['certificate.certificate'].sudo().search(
            [
                ('id', '=', cer_id),
                ('customer_id', '=', request.env.user.partner_id.id),
            ],
            limit=1,
        )
        if not certificate:
            return request.redirect('/my/certificates')
        values = {
            'my_certificates': certificate,
            'page_name': 'certificate_form',
        }
        return request.render(
            "certificate_license_expiry.certificates_portal_form_template",
            values,
        )


class CertificatePortal(portal.CustomerPortal):
    """Register certificate portal home counter."""

    def _prepare_portal_counter_values(self, counter):
        """Return model, domain, and access mode for certificate count."""
        if counter == 'certificate_count':
            domain = [('customer_id', '=', request.env.user.partner_id.id)]
            return 'certificate.certificate', domain, 'sudo'
        return super()._prepare_portal_counter_values(counter)
