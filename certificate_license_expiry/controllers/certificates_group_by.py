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


class CertificatesGroupBy(http.Controller):
    """Controller for grouping customer certificates in the portal."""

    @http.route(['/certificatesgroupby'], type='jsonrpc', auth="user", website=True)
    def certificates_group_by(self, **kwargs):
        """Return rendered grouped certificates template for portal RPC."""
        grouped_certificates = []
        group_value = kwargs.get("search_value")
        partner_id = request.env.user.partner_id.id
        if group_value == '1':
            type_ids = request.env['certificate.type'].sudo().search([])
            for cert_type in type_ids:
                certificates_ids = request.env['certificate.certificate'].sudo().search([
                    ('certificates_types_id', '=', cert_type.id),
                    ('customer_id', '=', partner_id),
                ])
                if certificates_ids:
                    grouped_certificates.append({
                        'name': cert_type.certificate_type,
                        'data': certificates_ids,
                    })
        elif group_value == '2':
            tag_ids = request.env['certificate.tag'].sudo().search([])
            for tag in tag_ids:
                certificates_ids = request.env['certificate.certificate'].sudo().search([
                    ('certificates_tags_ids', 'in', [tag.id]),
                    ('customer_id', '=', partner_id),
                ])
                if certificates_ids:
                    grouped_certificates.append({
                        'name': tag.certificates_tags,
                        'data': certificates_ids,
                    })
        values = {
            'certificates': grouped_certificates,
        }
        return request.env['ir.ui.view']._render_template(
            'certificate_license_expiry.certificates_group_by_template',
            values,
        )
