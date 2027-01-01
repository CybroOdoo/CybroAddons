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

from .livestock import SPECIES


class AgricultureAnimal(models.Model):
    """#141 Ear-tag animal register."""
    _name = 'agriculture.animal'
    _description = 'Animal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'ear_tag'
    _order = 'ear_tag'

    ear_tag = fields.Char(required=True, tracking=True, copy=False)
    active = fields.Boolean(default=True)
    state = fields.Selection(
        [('active', 'Active'), ('sold', 'Sold'), ('dead', 'Dead')],
        string='Status', default='active', required=True, tracking=True, copy=False)
    farm_id = fields.Many2one('agriculture.farm', required=True, tracking=True, index=True)
    company_id = fields.Many2one(related='farm_id.company_id', store=True, precompute=True)
    flock_id = fields.Many2one('agriculture.flock', string='Batch', tracking=True,
                               domain="[('farm_id', '=', farm_id)]")
    species = fields.Selection(SPECIES, required=True)
    breed_id = fields.Many2one('agriculture.breed', domain="[('species', '=', species)]")
    purpose_ids = fields.Many2many('agriculture.animal.purpose')
    sex = fields.Selection([('female', 'Female'), ('male', 'Male')])
    birth_date = fields.Date()
    health_ids = fields.One2many('agriculture.animal.health', 'animal_id', string='Health Events')
    withdrawal_end = fields.Date(string='Withdrawal Until', compute='_compute_withdrawal')
    in_withdrawal = fields.Boolean(
        compute='_compute_withdrawal', search='_search_in_withdrawal',
        help="A medicine is still in its withdrawal period: do not sell this animal's milk or meat.")
    notes = fields.Text()

    _ear_tag_uniq = models.Constraint('unique(ear_tag, company_id)', 'This ear tag is already used.')

    @api.depends('health_ids.withdrawal_end')
    def _compute_withdrawal(self):
        today = fields.Date.context_today(self)
        for animal in self:
            ends = [end for end in animal.health_ids.mapped('withdrawal_end') if end]
            animal.withdrawal_end = max(ends, default=False)
            animal.in_withdrawal = bool(ends) and max(ends) >= today

    def _search_in_withdrawal(self, operator, value):
        # Odoo normalises boolean searches to 'in' / 'not in' and negates 'in' itself.
        if operator != 'in':
            return NotImplemented
        return [('health_ids.withdrawal_end', '>=', fields.Date.context_today(self))]

    @api.onchange('farm_id')
    def _onchange_farm_id(self):
        if self.flock_id and self.flock_id.farm_id != self.farm_id:
            self.flock_id = False

    @api.onchange('flock_id')
    def _onchange_flock_id(self):
        if self.flock_id:
            self.farm_id = self.flock_id.farm_id
            self.species = self.flock_id.species
            self.breed_id = self.flock_id.breed_id
            self.purpose_ids = self.flock_id.purpose_ids

    @api.onchange('species')
    def _onchange_species(self):
        if self.breed_id and self.breed_id.species != self.species:
            self.breed_id = False

    @api.constrains('flock_id', 'farm_id', 'species')
    def _check_flock(self):
        for animal in self.filtered('flock_id'):
            flock = animal.flock_id
            if flock.farm_id != animal.farm_id or flock.species != animal.species:
                raise ValidationError(self.env._(
                    "Animal %(tag)s and batch %(flock)s must have the same farm and species.",
                    tag=animal.ear_tag, flock=flock.name))

    def action_mark_sold(self):
        self.write({'state': 'sold'})

    def action_mark_dead(self):
        self.write({'state': 'dead'})

    def action_set_active(self):
        self.write({'state': 'active'})


class AgricultureAnimalHealth(models.Model):
    """#144 Health events and medicine withdrawal periods."""
    _name = 'agriculture.animal.health'
    _description = 'Animal Health Event'
    _order = 'date desc, id desc'

    animal_id = fields.Many2one('agriculture.animal', required=True, ondelete='cascade', index=True)
    farm_id = fields.Many2one(related='animal_id.farm_id', store=True)
    company_id = fields.Many2one(related='animal_id.company_id', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    kind = fields.Selection(
        [('vaccination', 'Vaccination'), ('treatment', 'Treatment'),
         ('deworming', 'Deworming'), ('checkup', 'Check-up')],
        required=True, default='treatment')
    medicine_id = fields.Many2one('product.product',
                                  domain="[('agri_type', '=', 'medicine')]")
    withdrawal_days = fields.Integer(
        help="Days after the medicine during which the animal's milk or meat must not be sold.")
    withdrawal_end = fields.Date(compute='_compute_withdrawal_end', store=True)
    note = fields.Char()

    @api.depends('date', 'withdrawal_days')
    def _compute_withdrawal_end(self):
        for event in self:
            event.withdrawal_end = (
                fields.Date.add(event.date, days=event.withdrawal_days)
                if event.date and event.withdrawal_days > 0 else False)

    @api.constrains('withdrawal_days')
    def _check_withdrawal_days(self):
        if any(event.withdrawal_days < 0 for event in self):
            raise ValidationError(self.env._("Withdrawal days cannot be negative."))
