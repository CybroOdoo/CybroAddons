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
#    If not, see <https://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models
from odoo.exceptions import UserError


class PharmaColdHoldLocationWizard(models.TransientModel):
    """Popup wizard to select or create a Temperature Hold location when none is configured during an excursion."""
    _name = 'pharma.cold.hold.location.wizard'
    _description = 'Select or Create Temperature Hold Area'

    excursion_id = fields.Many2one(
        comodel_name='pharma.cold.excursion',
        required=True,
        readonly=True,
    )
    mode = fields.Selection(
        selection=[
            ('select', 'Select Existing Location'),
            ('create', 'Create New Hold Area'),
        ],
        string='Action',
        default='select',
        required=True,
    )
    hold_location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Hold Area Location',
        domain="[('usage', '=', 'internal')]",
    )
    new_location_name = fields.Char(
        string='New Hold Area Name',
        default='Temperature Hold',
    )
    parent_location_id = fields.Many2one(
        comodel_name='stock.location',
        domain="[('usage', 'in', ('view', 'internal'))]",
        default=lambda self: self._default_parent_location_id(),
    )
    save_as_company_default = fields.Boolean(
        string='Save as Company Default Hold Location',
        default=True,
    )

    @api.model
    def _default_parent_location_id(self):
        company = self.env.company
        wh = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        return wh.view_location_id.id if wh and wh.view_location_id else False

    def action_apply_hold_location(self):
        """Assign or create the Temperature Hold location and quarantine affected excursion stock."""
        self.ensure_one()
        company = self.excursion_id.company_id or self.env.company

        if self.mode == 'select':
            if not self.hold_location_id:
                raise UserError(self.env._("Please select an existing internal location for the Hold Area."))
            loc = self.hold_location_id
            if not loc.pharma_is_temperature_hold:
                loc.sudo().write({'pharma_is_temperature_hold': True})
        else:
            name = (self.new_location_name or '').strip()
            if not name:
                raise UserError(self.env._("Please enter a name for the new Hold Area location."))
            loc = self.env['stock.location'].sudo().create({
                'name': name,
                'usage': 'internal',
                'location_id': self.parent_location_id.id if self.parent_location_id else False,
                'company_id': company.id,
                'pharma_is_temperature_hold': True,
            })

        if self.save_as_company_default or not company.pharma_temperature_hold_location_id:
            company.sudo().write({'pharma_temperature_hold_location_id': loc.id})

        self.excursion_id.action_quarantine_affected_stock()
        return {'type': 'ir.actions.act_window_close'}

