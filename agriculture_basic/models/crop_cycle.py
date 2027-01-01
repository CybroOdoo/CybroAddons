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
from odoo.exceptions import UserError, ValidationError

ACTIVE_STATES = ('confirmed', 'growing')


class AgricultureCropCycle(models.Model):
    _name = 'agriculture.crop.cycle'
    _description = 'Crop Cycle'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'agriculture.analytic.mixin']
    _order = 'date_sowing_planned desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    active = fields.Boolean(default=True)
    state = fields.Selection([
        ('draft', 'Draft'), ('confirmed', 'Confirmed'), ('growing', 'Growing'),
        ('harvested', 'Harvesting'), ('closed', 'Closed'), ('cancelled', 'Cancelled'),
    ], default='draft', required=True, copy=False, tracking=True)
    company_id = fields.Many2one(related='farm_id.company_id', store=True, precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    responsible_id = fields.Many2one('res.users', default=lambda self: self.env.user)

    farm_id = fields.Many2one('agriculture.farm', required=True, tracking=True)
    plot_id = fields.Many2one(
        'agriculture.plot', required=True, tracking=True, domain="[('farm_id', '=', farm_id)]")
    crop_id = fields.Many2one('agriculture.crop', required=True, tracking=True)
    variety_id = fields.Many2one('agriculture.crop.variety', domain="[('crop_id', '=', crop_id)]")
    stage_id = fields.Many2one('agriculture.growth.stage', domain="[('crop_id', '=', crop_id)]", tracking=True)
    season_id = fields.Many2one('agriculture.season', tracking=True)

    area = fields.Float(string='Area (acres)', required=True, tracking=True)
    date_sowing_planned = fields.Date(string='Planned Sowing', required=True, tracking=True)
    date_harvest_planned = fields.Date(string='Planned Harvest', required=True, tracking=True)
    date_sowing_actual = fields.Date(string='Actual Sowing', copy=False, tracking=True)
    date_harvest_actual = fields.Date(string='Actual Harvest', copy=False, tracking=True)
    planned_yield = fields.Float(string='Planned Yield (kg)')
    planned_cost = fields.Monetary()
    cost_per_acre = fields.Monetary(
        string='Cost per Acre', compute='_compute_cost_per_acre', currency_field='currency_id')
    harvest_ids = fields.One2many('agriculture.harvest', 'cycle_id', string='Harvests')
    harvest_count = fields.Integer(compute='_compute_harvest')
    harvested_qty = fields.Float(string='Harvested Quantity', compute='_compute_harvest', digits='Product Unit')
    yield_per_acre = fields.Float(string='Yield per Acre', compute='_compute_harvest')
    harvest_uom_id = fields.Many2one(related='crop_id.product_tmpl_id.uom_id', string='Harvest Unit')
    notes = fields.Html()

    @api.depends('total_cost', 'area')
    def _compute_cost_per_acre(self):
        for cycle in self:
            cycle.cost_per_acre = cycle.total_cost / cycle.area if cycle.area else 0.0

    # ------------------------------------------------------------------ onchanges
    @api.onchange('plot_id')
    def _onchange_plot_id(self):
        if self.plot_id:
            self.area = self.plot_id.area
            self.farm_id = self.plot_id.farm_id

    @api.onchange('farm_id')
    def _onchange_farm_id(self):
        if self.plot_id and self.plot_id.farm_id != self.farm_id:
            self.plot_id = False

    @api.onchange('crop_id')
    def _onchange_crop_id(self):
        self.variety_id = False
        self.stage_id = False

    @api.depends('harvest_ids.state', 'harvest_ids.good_qty', 'area')
    def _compute_harvest(self):
        for cycle in self:
            done = cycle.harvest_ids.filtered(lambda h: h.state == 'done')
            cycle.harvest_count = len(cycle.harvest_ids)
            cycle.harvested_qty = sum(done.mapped('good_qty'))
            cycle.yield_per_acre = (
                cycle.harvested_qty / cycle.area if cycle.area else 0.0
            )

    @api.onchange('crop_id', 'variety_id', 'date_sowing_planned')
    def _onchange_planned_harvest(self):
        days = self.variety_id.maturity_days or self.crop_id.duration_days
        if days and self.date_sowing_planned:
            self.date_harvest_planned = fields.Date.add(
                self.date_sowing_planned,
                days=days,
            )

    # ------------------------------------------------------------------ constraints
    @api.constrains('date_sowing_planned', 'date_harvest_planned')
    def _check_dates(self):
        for cycle in self:
            if cycle.date_harvest_planned < cycle.date_sowing_planned:
                raise ValidationError(self.env._("Planned harvest cannot be before planned sowing."))

    @api.constrains('area', 'plot_id')
    def _check_area(self):
        for cycle in self:
            if cycle.area <= 0:
                raise ValidationError(self.env._("Cycle area must be greater than zero."))
            if cycle.area > cycle.plot_id.area:
                raise ValidationError(self.env._(
                    "Cycle area (%(area)s) exceeds plot area (%(plot_area)s).",
                    area=cycle.area, plot_area=cycle.plot_id.area))

    @api.constrains('farm_id', 'plot_id')
    def _check_plot_farm(self):
        for cycle in self:
            if cycle.plot_id.farm_id != cycle.farm_id:
                raise ValidationError(self.env._("The plot must belong to the selected farm."))

    @api.constrains('plot_id', 'date_sowing_planned', 'date_harvest_planned', 'state')
    def _check_overlap(self):
        # A draft is only a plan; the plot must be free from the moment the cycle is confirmed.
        for cycle in self.filtered(lambda c: c.state in ACTIVE_STATES):
            cycle._check_plot_free()

    def _check_plot_free(self):
        """Raise if another live cycle uses this plot in the same period (unless intercropping is allowed)."""
        self.ensure_one()
        if self.plot_id.allow_intercropping:
            return
        overlap = self.search([
            ('id', '!=', self.id),
            ('plot_id', '=', self.plot_id.id),
            ('state', 'in', ACTIVE_STATES),
            ('date_sowing_planned', '<=', self.date_harvest_planned),
            ('date_harvest_planned', '>=', self.date_sowing_planned),
        ], limit=1)
        if overlap:
            raise ValidationError(self.env._(
                "Plot %(plot)s is not available: crop cycle %(ref)s is already running on it in that period.",
                plot=self.plot_id.display_name, ref=overlap.name))

    # ------------------------------------------------------------------ CRUD
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.crop.cycle') or 'New'
        cycles = super().create(vals_list)
        if any(cycle.state != 'draft' for cycle in cycles):
            raise UserError(self.env._("The status cannot be changed directly. Use the buttons on the form."))
        return cycles

    def write(self, vals):
        if 'state' in vals and any(cycle.state != vals['state'] for cycle in self):
            raise UserError(self.env._("The status cannot be changed directly. Use the buttons on the form."))
        return super().write(vals)

    def _set_state(self, state, **vals):
        """The only way to change the status. An import or API call cannot use a private method."""
        return super().write({'state': state, **vals})  # pylint: disable=super-method-mismatch

    @api.ondelete(at_uninstall=False)
    def _unlink_except_started(self):
        if any(cycle.state not in ('draft', 'cancelled') for cycle in self):
            raise UserError(self.env._("Only draft or cancelled crop cycles can be deleted."))

    # ------------------------------------------------------------------ lifecycle
    def _sync_plot_state(self):
        """Keep the plot status in step: occupied while a live cycle runs on it, available again afterwards."""
        for plot in self.plot_id:
            busy = self.search_count([('plot_id', '=', plot.id), ('state', 'in', ACTIVE_STATES)])
            if busy and plot.state in ('available', 'fallow'):
                plot.state = 'occupied'
            elif not busy and plot.state == 'occupied':
                plot.state = 'available'

    def action_confirm(self):
        for cycle in self.filtered(lambda c: c.state == 'draft'):
            cycle._check_plot_free()
            cycle._set_state('confirmed')
            cycle._after_confirm()
        self._sync_plot_state()
        return True

    def _after_confirm(self):
        """Create the crop-cycle analytic account once; activity add-ons can extend this hook."""
        for cycle in self:
            cycle._create_analytic_account(
                label=f"{cycle.crop_id.display_name} - {cycle.name}")

    def action_start_growing(self):
        for cycle in self.filtered(lambda c: c.state == 'confirmed'):
            cycle.write({
                'state': 'growing',
                'date_sowing_actual': cycle.date_sowing_actual or fields.Date.context_today(cycle),
            })
        return True

    def action_start_harvesting(self):
        for cycle in self.filtered(lambda c: c.state == 'growing'):
            cycle.write({
                'state': 'harvested',
                'date_harvest_actual': cycle.date_harvest_actual or fields.Date.context_today(
                    cycle
                ),
            })
        self._sync_plot_state()
        return True

    def _check_can_close(self):
        """Block closing while harvests are still in draft. Extensions can add more checks."""
        self.ensure_one()
        if any(harvest.state == 'draft' for harvest in self.harvest_ids):
            raise UserError(
                self.env._(
                    "Validate or cancel the draft harvests of %s first.",
                    self.name
                )
            )

    def action_close(self):
        cycles = self.filtered(lambda c: c.state in ('growing', 'harvested'))
        for cycle in cycles:
            cycle._check_can_close()
        cycles._set_state('closed')
        self._sync_plot_state()
        return True

    def action_cancel(self):
        self.filtered(lambda c: c.state in ('draft', 'confirmed')).write({'state': 'cancelled'})
        self._sync_plot_state()
        return True

    def action_draft(self):
        self.filtered(lambda c: c.state == 'cancelled').write({'state': 'draft'})
        return True

    def action_view_harvests(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Harvests"),
            'res_model': 'agriculture.harvest',
            'view_mode': 'list,form',
            'domain': [('cycle_id', '=', self.id)],
            'context': {'default_cycle_id': self.id},
        }
