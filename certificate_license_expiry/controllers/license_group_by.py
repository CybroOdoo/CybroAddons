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


class LicenseGroupBy(http.Controller):
    """Controller for grouping customer licenses in the portal."""

    @http.route(['/licensegroupby'], type='jsonrpc', auth="user", website=True)
    def license_group_by(self, **kwargs):
        """Return rendered grouped licenses template for portal RPC."""
        grouped_licenses = []
        group_value = kwargs.get("search_value")
        partner_id = request.env.user.partner_id.id
        if group_value == '1':
            type_ids = request.env['certificate.license.type'].sudo().search([])
            for lic_type in type_ids:
                license_ids = request.env['certificate.license'].sudo().search([
                    ('license_types_id', '=', lic_type.id),
                    ('customer_id', '=', partner_id),
                ])
                if license_ids:
                    grouped_licenses.append({
                        'name': lic_type.license_type,
                        'data': license_ids,
                    })
        elif group_value == '2':
            tag_ids = request.env['certificate.license.tag'].sudo().search([])
            for tag in tag_ids:
                license_ids = request.env['certificate.license'].sudo().search([
                    ('license_tags_ids', 'in', [tag.id]),
                    ('customer_id', '=', partner_id),
                ])
                if license_ids:
                    grouped_licenses.append({
                        'name': tag.license_tag,
                        'data': license_ids,
                    })
        values = {
            'license': grouped_licenses,
        }
        return request.env['ir.ui.view']._render_template(
            'certificate_license_expiry.license_group_by_template',
            values,
        )
