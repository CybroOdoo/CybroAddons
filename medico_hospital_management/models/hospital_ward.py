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
#############################################################################
from __future__ import annotations

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class HospitalWard(models.Model):
    """Represents a physical hospital ward (e.g. ICU, Maternity) that groups
    a set of beds. Bed occupancy here is aggregated from ``hospital.bed``
    and is used to track available capacity for IPD admissions.
    """
    _name = 'hospital.ward'
    _description = 'Hospital Ward'
    _inherit = ['mail.thread']
    _order = 'name'
    _check_company_auto = True

    name = fields.Char(string='Ward Name', required=True, tracking=True)
    code = fields.Char(string='Ward Code')
    ward_type = fields.Selection(
        selection=[
            ('general', 'General'),
            ('icu', 'ICU'),
            ('emergency', 'Emergency'),
            ('maternity', 'Maternity'),
            ('pediatric', 'Pediatric'),
            ('surgical', 'Surgical'),
            ('psychiatric', 'Psychiatric'),
            ('oncology', 'Oncology'),
        ],
        string='Ward Type',
        required=True,
        default='general',
        tracking=True,
    )
    capacity = fields.Integer(string='Total Capacity', default=0)
    floor = fields.Char(string='Floor / Location')
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    bed_ids = fields.One2many(
        comodel_name='hospital.bed',
        inverse_name='ward_id',
        string='Beds',
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        default=lambda self: self.env.company,
        required=True,
        index=True,
    )

    total_beds = fields.Integer(
        compute='_compute_bed_stats',
        string='Total Beds',
    )
    available_beds = fields.Integer(
        compute='_compute_bed_stats',
        string='Available Beds',
    )
    occupied_beds = fields.Integer(
        compute='_compute_bed_stats',
        string='Occupied Beds',
    )
    occupancy_rate = fields.Float(
        compute='_compute_bed_stats',
        string='Occupancy %',
    )

    @api.depends('bed_ids', 'bed_ids.state')
    def _compute_bed_stats(self):
        """Aggregate bed counts and occupancy rate for the ward from the
        current state of its beds.
        """
        for ward in self:
            beds = ward.bed_ids
            ward.total_beds = len(beds)
            ward.occupied_beds = len(beds.filtered(lambda b: b.state == 'occupied'))
            ward.available_beds = len(beds.filtered(lambda b: b.state == 'available'))
            ward.occupancy_rate = (
                (ward.occupied_beds / ward.total_beds * 100)
                if ward.total_beds
                else 0.0
            )

    @api.ondelete(at_uninstall=False)
    def _unlink_except_has_occupied_beds(self) -> None:
        """Block deletion of a ward that still has patients in it, to avoid
        orphaning active IPD admissions/beds.
        """
        blocked = self.filtered(
            lambda rec: rec.bed_ids.filtered(lambda bed: bed.state == 'occupied')
        )
        if blocked:
            raise UserError(_(
                "You cannot delete ward '%(name)s' because it has "
                "occupied beds.",
                name=blocked[0].name,
            ))

    def action_archive(self):
        """Archive wards (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to archive wards."))
        blocked = self.filtered(
            lambda rec: rec.bed_ids.filtered(lambda bed: bed.state == 'occupied')
        )
        if blocked:
            raise UserError(_(
                "You cannot archive ward '%(name)s' because it has occupied beds.",
                name=blocked[0].name,
            ))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive wards (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to unarchive wards."))
        return super().action_unarchive()


class HospitalBed(models.Model):
    """Represents a single physical bed belonging to a ``hospital.ward``.
    Its ``state`` drives bed availability for IPD admissions: a bed is
    assigned to a patient/IPD record on admission and freed on discharge
    or cancellation.
    """
    _name = 'hospital.bed'
    _description = 'Hospital Bed'
    _inherit = ['mail.thread']
    _order = 'ward_id, name'
    _check_company_auto = True

    name = fields.Char(string='Bed Number', required=True, tracking=True)
    ward_id = fields.Many2one(
        comodel_name='hospital.ward',
        string='Ward',
        required=True,
        ondelete='cascade',
        index=True,
        check_company=True,
    )
    bed_type = fields.Selection(
        selection=[
            ('standard', 'Standard'),
            ('deluxe', 'Deluxe'),
            ('icu', 'ICU'),
            ('isolation', 'Isolation'),
        ],
        string='Bed Type',
        default='standard',
        required=True,
    )
    state = fields.Selection(
        selection=[
            ('available', 'Available'),
            ('occupied', 'Occupied'),
            ('maintenance', 'Under Maintenance'),
            ('reserved', 'Reserved'),
        ],
        string='Status',
        default='available',
        required=True,
        tracking=True,
        index=True,
    )
    patient_id = fields.Many2one(
        comodel_name='hospital.patient',
        string='Current Patient',
        readonly=True,
    )
    ipd_id = fields.Many2one(
        comodel_name='hospital.ipd',
        string='IPD Record',
        readonly=True,
    )
    active = fields.Boolean(default=True)

    company_id = fields.Many2one(
        comodel_name='res.company',
        related='ward_id.company_id',
        store=True,
        readonly=True,
    )

    _bed_ward_uniq = models.Constraint(
        'unique(ward_id, name)',
        'Bed number must be unique per ward!',
    )

    def action_set_reserved(self):
        """Mark available beds as reserved."""
        for bed in self.filtered(lambda b: b.state == 'available'):
            bed.state = 'reserved'
        return True

    def action_set_reserve(self):
        """Alias for action_set_reserved."""
        return self.action_set_reserved()

    def action_set_maintenance(self):
        """Mark available beds as under maintenance."""
        for bed in self.filtered(lambda b: b.state == 'available'):
            bed.state = 'maintenance'
        return True

    def action_set_available(self):
        """Mark maintenance or reserved beds as available."""
        for bed in self.filtered(lambda b: b.state in ('maintenance', 'reserved')):
            bed.state = 'available'
        return True

    def _allocate_to_patient(self, patient_id, ipd_id):
        """Assign this bed to a patient's IPD admission. Called from
        ``hospital.ipd.action_admit``. Raises if the bed is not currently
        available or reserved, guarding against double-booking the same bed.
        """
        self.ensure_one()
        if self.state not in ('available', 'reserved'):
            raise UserError(_("Bed %s is not available.", self.name))
        self.write({
            'state': 'occupied',
            'patient_id': patient_id,
            'ipd_id': ipd_id,
        })

    def _release(self):
        """Free the bed (back to available) and clear its patient/IPD
        links. Called on discharge or cancellation of an IPD admission.
        """
        self.ensure_one()
        self.write({
            'state': 'available',
            'patient_id': False,
            'ipd_id': False,
        })

    @api.ondelete(at_uninstall=False)
    def _unlink_except_occupied(self) -> None:
        """Block deletion of a bed while it is occupied, since that would
        silently strand the linked patient/IPD record's bed assignment.
        """
        blocked = self.filtered(lambda rec: rec.state == 'occupied')
        if blocked:
            raise UserError(_(
                "You cannot delete bed '%(name)s' because it is "
                "currently occupied.",
                name=blocked[0].name,
            ))

    def action_archive(self):
        """Archive beds (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to archive beds."))
        blocked = self.filtered(lambda rec: rec.state == 'occupied')
        if blocked:
            raise UserError(_(
                "You cannot archive bed '%(name)s' because it is currently occupied.",
                name=blocked[0].name,
            ))
        return super().action_archive()

    def action_unarchive(self):
        """Unarchive beds (hospital managers only)."""
        if not self.env.user.has_group('medico_hospital_management.group_hospital_manager'):
            raise UserError(_("Only hospital managers are allowed to unarchive beds."))
        return super().action_unarchive()

