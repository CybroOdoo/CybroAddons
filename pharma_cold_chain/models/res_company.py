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
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    """Adds default Temperature Hold location configuration to the company."""
    _inherit = 'res.company'

    pharma_temperature_hold_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Default Temperature Hold Location',
        domain="[('usage', '=', 'internal')]",
        help='Default physical location outside active picking stock where items undergoing cold chain investigation are held.',
    )

    @api.constrains('pharma_temperature_hold_location_id')
    def _check_pharma_temperature_hold_location(self):
        for company in self:
            location = company.pharma_temperature_hold_location_id
            if location and location.usage != 'internal':
                raise ValidationError(self.env._(
                    "The Temperature Hold Location must be an internal location."))

    def _sync_temperature_hold_flag(self):
        """Ensure any location selected as the company hold area has Temperature Hold Location enabled."""
        locations = self.mapped('pharma_temperature_hold_location_id').filtered(
            lambda loc: not loc.pharma_is_temperature_hold
        )
        if locations:
            locations.sudo().write({'pharma_is_temperature_hold': True})

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._sync_temperature_hold_flag()
        return companies

    def write(self, vals):
        res = super().write(vals)
        if 'pharma_temperature_hold_location_id' in vals:
            self._sync_temperature_hold_flag()
        return res

