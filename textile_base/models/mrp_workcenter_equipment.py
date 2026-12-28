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


class MrpWorkcenterEquipment(models.Model):
    """Link maintenance equipment records to manufacturing work centers."""

    _name = 'mrp.workcenter.equipment'
    _description = 'Work Center Equipment Line'
    _order = 'id'

    workcenter_id = fields.Many2one(
        'mrp.workcenter',
        string='Work Center',
        required=True,
        ondelete='cascade',
    )
    company_id = fields.Many2one(
        'res.company',
        related='workcenter_id.company_id',
        store=True,
    )
    equipment_id = fields.Many2one(
        'maintenance.equipment',
        required=True,
        check_company=True,
    )
    asset_no = fields.Char(
        related='equipment_id.asset_no',
        readonly=True,
    )
    category_id = fields.Many2one(
        'maintenance.equipment.category',
        related='equipment_id.category_id',
        readonly=True,
    )
    model = fields.Char(
        related='equipment_id.model',
        readonly=True,
    )
    serial_no = fields.Char(
        string='Serial Number',
        related='equipment_id.serial_no',
        readonly=True,
    )
    maintenance_team_id = fields.Many2one(
        'maintenance.team',
        related='equipment_id.maintenance_team_id',
        readonly=True,
    )
    technician_user_id = fields.Many2one(
        'res.users',
        string='Technician',
        related='equipment_id.technician_user_id',
        readonly=True,
    )
    next_schedule_date = fields.Date(
        string='Next Scheduled Date',
        related='equipment_id.next_schedule_date',
        readonly=True,
    )

    _unique_workcenter_equipment = models.UniqueIndex(
        '(workcenter_id, equipment_id)',
        'This equipment is already added to this work center.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create lines and sync each equipment's assigned work center."""
        records = super().create(vals_list)
        for rec in records:
            if rec.equipment_id and rec.workcenter_id:
                rec.equipment_id.workcenter_id = rec.workcenter_id
        return records

    def write(self, vals):
        """Update lines and keep each equipment's work center in sync."""
        res = super().write(vals)
        if 'equipment_id' in vals or 'workcenter_id' in vals:
            for rec in self:
                if rec.equipment_id and rec.workcenter_id:
                    rec.equipment_id.workcenter_id = rec.workcenter_id
        return res

    def unlink(self):
        """Unlink lines and clear equipment work center references."""
        to_clear = [
            (rec.equipment_id, rec.workcenter_id)
            for rec in self
            if rec.equipment_id.workcenter_id == rec.workcenter_id
        ]
        res = super().unlink()
        for equipment, wc in to_clear:
            if equipment.exists() and equipment.workcenter_id == wc:
                equipment.workcenter_id = False
        return res
