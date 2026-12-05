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


class MyLicense(http.Controller):
    """Portal controller for customer license list and form views."""

    def _get_tickets_domain(self):
        """Return domain restricted to the logged-in customer's partner."""
        return [('customer_id', '=', request.env.user.partner_id.id)]

    @http.route(['/my/license'], type='http', auth="user", website=True)
    def get_my_license(self):
        """Render the logged-in customer's licenses portal list."""
        domain = self._get_tickets_domain()
        license_records = request.env['certificate.license'].sudo().search(domain)
        values = {
            'license': license_records,
            'page_name': 'license',
        }
        return request.render(
            "certificate_license_expiry.portal_my_license",
            values,
        )

    @http.route(
        ['/my/license/form/<int:lic_id>'],
        type='http',
        auth="user",
        website=True,
    )
    def get_my_license_form(self, lic_id):
        """Render the portal detail view for a single customer license."""
        license_record = request.env['certificate.license'].sudo().search(
            [
                ('id', '=', lic_id),
                ('customer_id', '=', request.env.user.partner_id.id),
            ],
            limit=1,
        )
        if not license_record:
            return request.redirect('/my/license')
        values = {
            'my_license': license_record,
            'page_name': 'license_form',
        }
        return request.render(
            "certificate_license_expiry.license_portal_form_template",
            values,
        )


class LicensePortal(portal.CustomerPortal):
    """Register license portal home counter."""

    def _prepare_portal_counter_values(self, counter):
        """Return model, domain, and access mode for the license counter."""
        if counter == 'license_count':
            domain = [('customer_id', '=', request.env.user.partner_id.id)]
            return 'certificate.license', domain, 'sudo'
        return super()._prepare_portal_counter_values(counter)
