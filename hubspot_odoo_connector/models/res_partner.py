# -*- coding: utf-8 -*-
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
from odoo import api, fields, models


class ResPartner(models.Model):
    """ New fields related to hubspot connector """
    _inherit = 'res.partner'

    hs_object_id = fields.Char(string="Hubspot ID",
                               help="Hubspot ID associated with this record.")
    sync_mode = fields.Selection(
        selection=[('import', 'HS Imported'), ('export', 'HS Exported')],
        string='Sync Mode',
        help="The synchronization mode for the record.")
    hs_is_company = fields.Boolean(
        string="HubSpot Company",
        help="Treat this partner as a company (HubSpot company object), "
             "even when it has no VAT number.")

    @api.depends('hs_is_company')
    def _compute_is_company(self):
        """ HubSpot companies usually have no VAT; keep them companies when
        they are flagged as such and are their own commercial entity. """
        super()._compute_is_company()
        for partner in self:
            if partner.hs_is_company and \
                    partner.commercial_partner_id == partner:
                partner.is_company = True

    @api.model
    def _hubspot_company_vals(self, is_company):
        """Values to write so that a partner is (or is not) a company."""
        return {'hs_is_company': bool(is_company)}

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'default_is_company' in self.env.context \
                and 'hs_is_company' in fields_list:
            res['hs_is_company'] = bool(
                self.env.context['default_is_company'])
        return res
