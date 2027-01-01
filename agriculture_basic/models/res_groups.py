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
from odoo import api, models
from odoo.exceptions import AccessError


class ResGroups(models.Model):
    _inherit = 'res.groups'

    @api.model
    def agri_enable_feature(self, name):
        """Switch an agriculture feature on for every agriculture user (idempotent)."""
        if not (self.env.is_superuser() or self.env.user.has_group('base.group_system')):
            raise AccessError(self.env._("Only an administrator can switch agriculture features on."))
        feature = self.env.ref(f'agriculture_basic.group_feature_{name}', raise_if_not_found=False)
        viewers = self.env.ref('agriculture_basic.group_agri_viewer', raise_if_not_found=False)
        if feature and viewers and feature not in viewers.sudo().implied_ids:
            viewers.sudo()._apply_group(feature.sudo())
