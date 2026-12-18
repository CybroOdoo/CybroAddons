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
from .hr_employee import HOSPITAL_ROLE_GROUPS

# Order from most specific/highest privilege to lowest
HOSPITAL_ROLE_PRIORITY = [
    'manager',
    'doctor',
    'nurse',
    'pharmacist',
    'lab_technician',
    'receptionist',
    'billing',
]


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _get_hospital_role(self):
        """Determine the primary hospital role from user groups according to priority."""
        self.ensure_one()
        for role in HOSPITAL_ROLE_PRIORITY:
            xml_id = HOSPITAL_ROLE_GROUPS.get(role)
            if xml_id and self.has_group(xml_id):
                return role
        return False

    def _sync_hospital_role_to_employee(self):
        """Ensure linked employee has the matching hospital_role, creating one if missing."""
        if self.env.context.get('syncing_hospital_role'):
            return

        # Pre-resolve group IDs for efficiency
        role_group_ids = {}
        for role, xml_id in HOSPITAL_ROLE_GROUPS.items():
            grp = self.env.ref(xml_id, raise_if_not_found=False)
            if grp:
                role_group_ids[role] = grp.id

        for user in self:
            # Skip superuser, share (portal/public) users, or users without internal user group
            if user.id == 1 or user.share or not user.has_group('base.group_user'):
                continue

            user_group_ids = set(user.group_ids.ids)
            target_role = False
            for role in HOSPITAL_ROLE_PRIORITY:
                gid = role_group_ids.get(role)
                if gid and gid in user_group_ids:
                    target_role = role
                    break

            employees = user.employee_ids
            if target_role:
                if employees:
                    for emp in employees:
                        if emp.hospital_role != target_role:
                            emp.with_context(syncing_hospital_role=True).sudo().write({
                                'hospital_role': target_role,
                            })
                else:
                    emp_name = user.name or user.partner_id.name or user.login or _("Hospital Staff")
                    self.env['hr.employee'].with_context(syncing_hospital_role=True).sudo().create({
                        'name': emp_name,
                        'user_id': user.id,
                        'company_id': user.company_id.id or self.env.company.id,
                        'work_email': user.email or False,
                        'hospital_role': target_role,
                    })
            else:
                if employees:
                    for emp in employees:
                        if emp.hospital_role:
                            emp.with_context(syncing_hospital_role=True).sudo().write({
                                'hospital_role': False,
                            })

    def _has_hospital_group_changes(self, vals):
        """Check if vals contain changes related to hospital security groups."""
        if any(k.startswith(('sel_groups_', 'in_group_')) or 'role' in k or 'privilege' in k for k in vals):
            return True
        for k in ('group_ids', 'groups_id'):
            if k in vals:
                commands = vals[k]
                if not isinstance(commands, (list, tuple)):
                    continue
                hospital_group_ids = {
                    self.env.ref(xml_id, raise_if_not_found=False).id
                    for xml_id in HOSPITAL_ROLE_GROUPS.values()
                    if self.env.ref(xml_id, raise_if_not_found=False)
                }
                for cmd in commands:
                    if isinstance(cmd, (list, tuple)) and len(cmd) >= 2:
                        code = cmd[0]
                        if code in (4, 3) and cmd[1] in hospital_group_ids:
                            return True
                        elif code == 6 and any(gid in hospital_group_ids for gid in cmd[2]):
                            return True
                        elif code == 5 and hospital_group_ids:
                            return True
        return False

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if not self.env.context.get('syncing_hospital_role'):
            users._sync_hospital_role_to_employee()
        return users

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get('syncing_hospital_role') and self._has_hospital_group_changes(vals):
            self._sync_hospital_role_to_employee()
        return res
