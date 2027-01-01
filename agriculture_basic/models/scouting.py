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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AgricultureScouting(models.Model):
    """#98 What was found while walking the field, #99 how bad it is and how much of the field it touches."""
    _name = 'agriculture.scouting'
    _description = 'Crop Scouting'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', copy=False, readonly=True, default='New')
    cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', required=True, index=True, ondelete='restrict', tracking=True,
        domain=[('state', 'in', ('confirmed', 'growing', 'harvested'))])
    farm_id = fields.Many2one(related='cycle_id.farm_id', store=True)
    plot_id = fields.Many2one(related='cycle_id.plot_id', store=True)
    crop_id = fields.Many2one(related='cycle_id.crop_id', store=True)
    company_id = fields.Many2one(related='cycle_id.company_id', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    user_id = fields.Many2one('res.users', string='Scouted By', default=lambda self: self.env.user)
    issue_type = fields.Selection([
        ('pest', 'Pest'), ('disease', 'Disease'), ('weed', 'Weed'), ('deficiency', 'Nutrient Deficiency'),
        ('other', 'Other'),
    ], required=True, default='pest', tracking=True)
    issue = fields.Char(string='Issue Observed', required=True, help='For example aphids or late blight.')
    severity = fields.Selection(
        [('low', 'Low'), ('medium', 'Medium'), ('high', 'High')], required=True, default='low', tracking=True)
    incidence = fields.Float(string='Area Affected (%)', aggregator='avg', tracking=True)
    description = fields.Text()
    state = fields.Selection([('open', 'Open'), ('closed', 'Closed')], default='open', required=True, copy=False,
                             tracking=True)

    @api.constrains('incidence')
    def _check_incidence(self):
        if any(not 0 <= record.incidence <= 100 for record in self):
            raise ValidationError(self.env._("The area affected must be between 0 and 100 %."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.scouting') or 'New'
        return super().create(vals_list)

    def action_close(self):
        self.state = 'closed'
        return True

    def action_reopen(self):
        self.state = 'open'
        return True


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    scouting_ids = fields.One2many('agriculture.scouting', 'cycle_id')
    scouting_open_count = fields.Integer(string='Open Findings', compute='_compute_scouting_open_count')

    @api.depends('scouting_ids.state')
    def _compute_scouting_open_count(self):
        for cycle in self:
            cycle.scouting_open_count = len(cycle.scouting_ids.filtered(lambda record: record.state == 'open'))

    def action_view_scouting(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Crop Scouting"),
            'res_model': 'agriculture.scouting',
            'view_mode': 'list,form',
            'domain': [('cycle_id', '=', self.id)],
            'context': {'default_cycle_id': self.id},
        }
