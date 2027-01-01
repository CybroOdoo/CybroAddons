# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions (odoo@cybrosys.com)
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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    agri_consumption_location_id = fields.Many2one(
        'stock.location', string='Agriculture Consumption Location', readonly=True, copy=False,
        help='Virtual location the seed, feed and other inputs a farm uses up go to.')
    agri_harvest_location_id = fields.Many2one(
        'stock.location', string='Agriculture Harvest Location', readonly=True, copy=False,
        help='Virtual location the harvest and the livestock produce come from.')

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        categories = self.env['product.category'].sudo().search([('agri_farm_code', '!=', False)])
        categories._agri_use_average_cost(companies)
        return companies

    def _agri_location(self, field):
        """The virtual farm location in `field`, created the first time it is needed."""
        self.ensure_one()
        company = self.sudo()
        if not company[field]:
            name, usage = {
                'agri_consumption_location_id': (self.env._('Agriculture Consumption'), 'inventory'),
                'agri_harvest_location_id': (self.env._('Agriculture Harvest'), 'production'),
            }[field]
            company[field] = self.env['stock.location'].sudo().with_company(company).create({
                'name': name, 'usage': usage, 'company_id': company.id})
        return company[field]
