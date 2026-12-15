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
from odoo import models, fields


class QualityTeam(models.Model):
    _name = 'quality.team'
    _description = 'Quality Control Team'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True,
                       help='Unique name of the quality control team.')
    user_id = fields.Many2one('res.users', string='Team Leader',
                              help='User responsible for supervising team inspections.')
    member_ids = fields.Many2many('res.users', 'quality_team_user_rel', 'team_id', 'user_id', string='Team Members',
                                  help='Users designated as members of this quality control team.')
    active = fields.Boolean(default=True, help='Archived teams cannot receive new assignments.')

    check_ids = fields.One2many('quality.check', 'team_id', string='Quality Checks',
                                help='Quality checks currently assigned to or processed by this team.')
    alert_ids = fields.One2many('quality.alert', 'team_id', string='Quality Alerts',
                                help='Quality alerts currently assigned to or processed by this team.')

    check_count = fields.Integer(compute='_compute_check_alert_count', string='Checks Count',
                                 help='Total number of quality checks managed by this team.')
    alert_count = fields.Integer(compute='_compute_check_alert_count', string='Alerts Count',
                                 help='Total number of quality alerts managed by this team.')

    def _compute_check_alert_count(self):
        """Compute the number of quality checks and quality alerts of the team."""
        for team in self:
            team.check_count = self.env['quality.check'].search_count([('team_id', '=', team.id)])
            team.alert_count = self.env['quality.alert'].search_count([('team_id', '=', team.id)])

    def action_view_checks(self):
        """Open the quality checks of this team."""
        self.ensure_one()
        return {
            'name': self.env._('Quality Checks'),
            'type': 'ir.actions.act_window',
            'res_model': 'quality.check',
            'view_mode': 'list,form',
            'domain': [('team_id', '=', self.id)],
            'context': {'default_team_id': self.id},
        }

    def action_view_alerts(self):
        """Open the quality alerts of this team."""

        self.ensure_one()
        return {
            'name': self.env._('Quality Alerts'),
            'type': 'ir.actions.act_window',
            'res_model': 'quality.alert',
            'view_mode': 'list,form',
            'domain': [('team_id', '=', self.id)],
            'context': {'default_team_id': self.id},
        }
