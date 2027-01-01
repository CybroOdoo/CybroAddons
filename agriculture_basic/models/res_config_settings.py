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
from odoo import fields, models

VIEWER = 'agriculture_basic.group_agri_viewer'


# Dependencies between features.
# Enabling a dependent feature automatically enables its prerequisites.
AGRI_NEEDS = {
    'growth': ['livestock'],
    'poultry': ['growth', 'livestock'],
    'animal': ['growth', 'livestock'],
    'livestock_sale': ['animal', 'growth', 'livestock'],
}


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # Feature visibility switches.
    # These control access through security groups.
    group_agri_feature_finance = fields.Boolean(
        string='Crop Budget and Cost Statement',
        implied_group='agriculture_basic.group_feature_finance',
        group=VIEWER,
    )

    group_agri_feature_equipment = fields.Boolean(
        string='Farm Equipment',
        implied_group='agriculture_basic.group_feature_equipment',
        group=VIEWER,
    )

    group_agri_feature_irrigation = fields.Boolean(
        string='Irrigation',
        implied_group='agriculture_basic.group_feature_irrigation',
        group=VIEWER,
    )

    group_agri_feature_labour = fields.Boolean(
        string='Labour and Timesheets',
        implied_group='agriculture_basic.group_feature_labour',
        group=VIEWER,
    )

    group_agri_feature_weather = fields.Boolean(
        string='Weather Logs',
        implied_group='agriculture_basic.group_feature_weather',
        group=VIEWER,
    )

    group_agri_feature_health = fields.Boolean(
        string='Crop Scouting',
        implied_group='agriculture_basic.group_feature_health',
        group=VIEWER,
    )

    group_agri_feature_livestock = fields.Boolean(
        string='Livestock Batches',
        implied_group='agriculture_basic.group_feature_livestock',
        group=VIEWER,
    )

    group_agri_feature_growth = fields.Boolean(
        string='Weight and Growth',
        implied_group='agriculture_basic.group_feature_growth',
        group=VIEWER,
    )

    group_agri_feature_poultry = fields.Boolean(
        string='Poultry',
        implied_group='agriculture_basic.group_feature_poultry',
        group=VIEWER,
    )

    group_agri_feature_animal = fields.Boolean(
        string='Individual Animals',
        implied_group='agriculture_basic.group_feature_animal',
        group=VIEWER,
    )

    group_agri_feature_livestock_sale = fields.Boolean(
        string='Sell Animals',
        implied_group='agriculture_basic.group_feature_livestock_sale',
        group=VIEWER,
    )

    group_agri_feature_sale = fields.Boolean(
        string='Sell Harvested Produce',
        implied_group='agriculture_basic.group_feature_sale',
        group=VIEWER,
    )

    def set_values(self):
        # Enable prerequisite features automatically.
        for short, needs in AGRI_NEEDS.items():
            if self[f'group_agri_feature_{short}']:
                for need in needs:
                    self[f'group_agri_feature_{need}'] = True

        return super().set_values()
