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


class MyCertificatesSearch(http.Controller):
    """Controller for searching customer certificates in the portal."""

    @http.route(['/certificatesearch'], type='jsonrpc', auth="user", website=True)
    def certificates_search(self, **kwargs):
        """Return rendered certificate list matching the search term."""
        search_value = kwargs.get("search_value")
        domain = [('customer_id', '=', request.env.user.partner_id.id)]
        if search_value:
            domain.append(('certificate_number', 'ilike', search_value))
        certificates = request.env['certificate.certificate'].sudo().search(domain)
        return request.env['ir.ui.view']._render_template(
            'certificate_license_expiry.portal_my_certificates_tree',
            {'certificates': certificates},
        )
