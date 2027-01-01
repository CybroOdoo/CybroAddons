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

HARVESTABLE_STATES = ('growing', 'harvested')


class AgricultureHarvest(models.Model):
    _name = 'agriculture.harvest'
    _description = 'Harvest'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', copy=False, readonly=True, default='New')
    cycle_id = fields.Many2one(
        'agriculture.crop.cycle', string='Crop Cycle', required=True, index=True, tracking=True,
        domain=[('state', 'in', HARVESTABLE_STATES)])
    farm_id = fields.Many2one(related='cycle_id.farm_id', store=True)
    plot_id = fields.Many2one(related='cycle_id.plot_id', store=True)
    crop_id = fields.Many2one(related='cycle_id.crop_id', store=True)
    company_id = fields.Many2one(related='cycle_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    product_tmpl_id = fields.Many2one(related='cycle_id.crop_id.product_tmpl_id', string='Produce Product')
    product_id = fields.Many2one(
        'product.product', string='Produce', compute='_compute_product_id', store=True, readonly=False,
        precompute=True, ondelete='restrict', tracking=True, domain="[('product_tmpl_id', '=', product_tmpl_id)]",
        help='The variant of the produce that was harvested.')
    uom_id = fields.Many2one(
        related='cycle_id.crop_id.product_tmpl_id.uom_id', string='Unit')
    date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Done'), ('cancelled', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    line_ids = fields.One2many('agriculture.harvest.line', 'harvest_id', string='Lines', copy=True)
    total_qty = fields.Float(compute='_compute_quantities', store=True, digits='Product Unit')
    good_qty = fields.Float(
        string='Saleable Quantity', compute='_compute_quantities', store=True, digits='Product Unit')
    notes = fields.Text()

    @api.depends('cycle_id.crop_id.product_tmpl_id')
    def _compute_product_id(self):
        for harvest in self:
            variants = harvest.product_tmpl_id.product_variant_ids
            if harvest.product_id and (harvest.state == 'done' or harvest.product_id in variants):
                continue
            # several variants: the user chooses. Harvests done before this field existed received the first one.
            harvest.product_id = variants[:1] if len(variants) == 1 or harvest.state == 'done' else False

    @api.constrains('product_id', 'cycle_id')
    def _check_product(self):
        for harvest in self:
            if harvest.state != 'done' and harvest.product_id and harvest.product_id.product_tmpl_id != harvest.product_tmpl_id:
                raise ValidationError(self.env._(
                    "%(product)s is not the produce of crop %(crop)s.",
                    product=harvest.product_id.display_name, crop=harvest.crop_id.name))

    @api.depends('line_ids.qty', 'line_ids.grade_id.is_waste')
    def _compute_quantities(self):
        for harvest in self:
            harvest.total_qty = sum(harvest.line_ids.mapped('qty'))
            harvest.good_qty = sum(
                harvest.line_ids.filtered(lambda line: not line.grade_id.is_waste).mapped('qty'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.harvest') or 'New'
        return super().create(vals_list)

    def write(self, vals):
        if 'state' in vals and any(harvest.state != vals['state'] for harvest in self):
            raise UserError(self.env._("The status cannot be changed directly. Use the buttons on the form."))
        if {'cycle_id', 'date', 'product_id'} & vals.keys() and any(h.state == 'done' for h in self):
            raise UserError(self.env._("A completed harvest cannot be changed."))
        return super().write(vals)

    def _set_state(self, state, **vals):
        """The only way to change the status. An import or API call cannot use a private method."""
        return super().write({'state': state, **vals})  # pylint: disable=super-method-mismatch

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(harvest.state == 'done' for harvest in self):
            raise UserError(self.env._("A completed harvest cannot be deleted."))

    def _check_before_done(self):
        self.ensure_one()
        if self.cycle_id.state not in HARVESTABLE_STATES:
            raise UserError(self.env._("The crop cycle must be Growing or Harvesting."))
        if not self.line_ids:
            raise UserError(self.env._("Add at least one harvest line."))
        if not self.product_tmpl_id:
            raise UserError(self.env._("Set a Produce Product on crop %s.", self.crop_id.name))
        if not self.product_id:
            raise UserError(self.env._("Choose which variant of %s was harvested.", self.product_tmpl_id.name))
        if not self.product_id.is_storable:
            raise UserError(self.env._("%s must track inventory.", self.product_id.display_name))
        if self.product_id.tracking == 'serial':
            raise UserError(self.env._("Produce can be tracked by lots, not by serial numbers."))

    def action_done(self):
        """Receive the saleable quantity into the farm warehouse, one lot per grade line."""
        self.check_access('write')
        for harvest in self.filtered(lambda h: h.state == 'draft'):
            harvest._check_before_done()
            harvest._receive_stock()
            harvest._set_state('done')
        return True

    def _receive_stock(self):
        self.ensure_one()
        # Farm users have no inventory rights: access to the harvest was checked in action_done().
        harvest = self.sudo().with_company(self.company_id)
        helper = harvest.env['agriculture.helper']
        product = harvest.product_id
        lines = harvest.line_ids.filtered(lambda line: not line.grade_id.is_waste)
        for index, line in enumerate(lines, start=1):
            lot = harvest.env['stock.lot']
            if product.tracking == 'lot':
                lot = lot.create({
                    'name': f'{harvest.name}/{line.grade_id.code}-{index}',
                    'product_id': product.id,
                    'company_id': harvest.company_id.id,
                    'agri_analytic_account_id': harvest.cycle_id.analytic_account_id.id,
                })
                line.lot_id = lot
            helper.receive(
                product, line.qty, harvest.farm_id.warehouse_id, harvest.cycle_id.name, harvest.name,
                lot=lot,
                extra={
                    'agri_analytic_account_id': harvest.cycle_id.analytic_account_id.id,
                    'agri_category': 'other',
                })

    def action_cancel(self):
        if any(harvest.state == 'done' for harvest in self):
            raise UserError(self.env._("A completed harvest cannot be cancelled."))
        self._set_state('cancelled')
        return True

    def action_draft(self):
        self.filtered(lambda h: h.state == 'cancelled')._set_state('draft')
        return True


class AgricultureHarvestLine(models.Model):
    _name = 'agriculture.harvest.line'
    _description = 'Harvest Line'

    harvest_id = fields.Many2one('agriculture.harvest', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='harvest_id.company_id', store=True)
    currency_id = fields.Many2one(related='harvest_id.currency_id')
    # stored, so that the yield analysis can group the lines by them
    date = fields.Date(related='harvest_id.date', store=True)
    state = fields.Selection(related='harvest_id.state', store=True)
    cycle_id = fields.Many2one(related='harvest_id.cycle_id', store=True)
    crop_id = fields.Many2one(related='harvest_id.crop_id', store=True)
    farm_id = fields.Many2one(related='harvest_id.farm_id', store=True)
    plot_id = fields.Many2one(related='harvest_id.plot_id', store=True)
    season_id = fields.Many2one(related='harvest_id.cycle_id.season_id', store=True)
    uom_id = fields.Many2one(related='harvest_id.uom_id')
    grade_id = fields.Many2one('agriculture.grade', required=True, ondelete='restrict')
    qty = fields.Float(string='Quantity', required=True, digits='Product Unit')
    lot_id = fields.Many2one('stock.lot', readonly=True, copy=False)

    @api.constrains('qty')
    def _check_qty(self):
        if any(line.qty <= 0 for line in self):
            raise ValidationError(self.env._("Harvest quantity must be greater than zero."))

    def _check_editable(self):
        if any(line.harvest_id.state == 'done' for line in self):
            raise UserError(self.env._("The lines of a completed harvest cannot be changed."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_editable()
        return lines

    def write(self, vals):
        self._check_editable()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        self._check_editable()
