# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies (<https://www.cybrosys.com>).
#    Author: Cybrosys Techno Solutions (<https://www.cybrosys.com>)
#
#    This program is free software: you can modify it under the terms of the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful, but
#    WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Remove the legacy window action by its external ID before XML loading."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    xml_id = env['ir.model.data'].search([
        ('module', '=', 'fleet_traccar_integration'),
        ('name', '=', 'action_fleet_traccar_config'),
        ('model', '=', 'ir.actions.act_window'),
    ])
    if xml_id:
        env[xml_id.model].browse(xml_id.res_id).exists().unlink()
        xml_id.exists().unlink()
    cr.execute("""
        UPDATE fleet_traccar_config
           SET sync_interval_minutes = 2
         WHERE sync_interval_minutes IS NULL OR sync_interval_minutes <= 0
    """)
