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
from odoo import fields, models


class MaintenanceRequest(models.Model):
    """Link maintenance requests to equipment assets and schedules."""

    _inherit = 'maintenance.request'

    asset_no = fields.Char(
        related='equipment_id.asset_no',
        store=True,
        readonly=True,
    )
    recurring_schedule_id = fields.Many2one(
        'equipment.recurring.schedule',
        readonly=True,
        copy=False,
    )
    recurring_type_id = fields.Many2one(
        'equipment.recurring.type',
    )
