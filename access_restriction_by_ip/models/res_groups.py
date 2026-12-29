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
from odoo import models


class ResGroups(models.Model):
    """Keep exactly one IP configurator when members are edited on groups."""
    _inherit = 'res.groups'

    def write(self, vals):
        if not {'user_ids', 'all_user_ids', 'implied_ids',
                'implied_by_ids'} & set(vals):
            return super().write(vals)
        users = self.env['res.users']
        previous = users._ip_configurators()
        was_valid = all(map(users._is_valid_ip_configurator, previous))
        res = super().write(vals)
        users._check_ip_configurator(previous, was_valid)
        return res
