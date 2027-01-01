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

OPEN_STATES = ('planned', 'in_progress')
WORKABLE_CYCLE_STATES = ('confirmed', 'growing', 'harvested')
INPUT_TYPES = ('seed', 'fertilizer', 'pesticide')


class AgricultureActivityType(models.Model):
    _name = 'agriculture.activity.type'
    _description = 'Field Activity Type'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    category = fields.Selection(
        [
            ('land_prep', 'Land Preparation'),
            ('sowing', 'Sowing / Planting'),
            ('irrigation', 'Irrigation'),
            ('fertilizing', 'Fertilizing'),
            ('spraying', 'Spraying / Crop Protection'),
            ('weeding', 'Weeding'),
            ('pruning', 'Pruning / Training'),
            ('harvesting', 'Harvesting'),
            ('other', 'Other'),
        ], required=True, default='other',
        help='Irrigation activities ask for the water used. A completed sowing starts '
             'the growing of the crop cycle.',
    )


class AgricultureFieldActivity(models.Model):
    _name = 'agriculture.field.activity'
    _description = 'Field Activity'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_planned, id'

    name = fields.Char(string='Title', required=True, tracking=True)
    cycle_id = fields.Many2one(
        'agriculture.crop.cycle',
        string='Crop Cycle',
        required=True,
        index=True,
        ondelete='restrict',
        tracking=True,
        domain=[('state', 'not in', ('closed', 'cancelled'))],
    )
    farm_id = fields.Many2one(related='cycle_id.farm_id', store=True)
    plot_id = fields.Many2one(related='cycle_id.plot_id', store=True)
    crop_id = fields.Many2one(related='cycle_id.crop_id', store=True)
    company_id = fields.Many2one(related='cycle_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    type_id = fields.Many2one(
        'agriculture.activity.type',
        required=True,
        ondelete='restrict',
        tracking=True,
    )
    category = fields.Selection(related='type_id.category', store=True)
    state = fields.Selection(
        [
            ('planned', 'Planned'),
            ('in_progress', 'In Progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ], default='planned', required=True, copy=False, tracking=True,
    )
    date_planned = fields.Date(
        string='Planned Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_done = fields.Date(string='Done On', readonly=True, copy=False)
    responsible_id = fields.Many2one('res.users', default=lambda self: self.env.user)
    input_ids = fields.One2many(
        'agriculture.field.activity.input',
        'activity_id',
        string='Products Used',
        copy=True,
    )
    input_cost = fields.Monetary(
        string='Cost of Products',
        compute='_compute_input_cost',
        store=True,
    )
    is_late = fields.Boolean(compute='_compute_is_late')
    notes = fields.Text()

    @api.depends('input_ids.cost')
    def _compute_input_cost(self):
        for activity in self:
            activity.input_cost = sum(activity.input_ids.mapped('cost'))

    @api.depends('state', 'date_planned')
    def _compute_is_late(self):
        today = fields.Date.context_today(self)
        for activity in self:
            activity.is_late = (
                activity.state in OPEN_STATES and bool(activity.date_planned)
                and activity.date_planned < today)

    @api.onchange('type_id')
    def _onchange_type_id(self):
        # follow the type, unless the user typed a title of their own
        if self.type_id and (not self.name or self.env['agriculture.activity.type'].with_context(
                active_test=False).search_count([('name', '=', self.name)], limit=1)):
            self.name = self.type_id.name

    def write(self, vals):
        locked = set(vals) - self._get_fields_open_when_done()
        if locked and any(activity.state == 'done' for activity in self) and not self.env.context.get('agri_reopen'):
            raise UserError(self.env._("A completed activity cannot be changed."))
        return super().write(vals)

    @api.model
    def _get_fields_open_when_done(self):
        # the chatter and the to-do list keep working
        return {'notes'} | {name for name in self._fields if name.startswith(('message_', 'activity_', 'website_'))}

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(activity.state == 'done' for activity in self):
            raise UserError(self.env._("A completed activity cannot be deleted."))

    # ------------------------------------------------------------------ workflow
    def _check_workable(self):
        for activity in self:
            if activity.cycle_id.state not in WORKABLE_CYCLE_STATES:
                raise UserError(self.env._(
                    "Crop cycle %s must be Confirmed, Growing or Harvesting to work on it.", activity.cycle_id.name))

    def action_start(self):
        activities = self.filtered(lambda activity: activity.state == 'planned')
        activities._check_workable()
        activities.state = 'in_progress'
        return True

    def action_done(self):
        """Use up the products and charge their cost to the crop cycle."""
        self.check_access('write')
        for activity in self.filtered(lambda a: a.state in OPEN_STATES):
            activity._check_workable()
            activity._check_before_done()
            activity.input_ids._consume()
            activity.write({
                'state': 'done',
                'date_done': fields.Date.context_today(activity),
            })
            if activity.category == 'sowing':
                activity.cycle_id.action_start_growing()
        return True

    def _check_before_done(self):
        """Hook: what must be filled in before the activity is completed."""
        self.ensure_one()

    def action_cancel(self):
        if any(activity.state == 'done' for activity in self):
            raise UserError(self.env._("A completed activity cannot be cancelled."))
        self.state = 'cancelled'
        return True

    def action_reset(self):
        self.filtered(lambda activity: activity.state == 'cancelled').state = 'planned'
        return True

    def action_reopen(self):
        """Undo a completed activity: the products go back into stock and their cost
        off the crop cycle."""
        if not self.env.user.has_group('agriculture_basic.group_agri_manager'):
            raise UserError(
                self.env._("Only a Farm Manager can reopen a completed activity."),
            )
        for activity in self.filtered(lambda a: a.state == 'done'):
            activity._check_workable()
            activity.input_ids._give_back()
            activity.with_context(agri_reopen=True).write({
                'state': 'in_progress',
                'date_done': False,
            })
        return True


class AgricultureFieldActivityInput(models.Model):
    _name = 'agriculture.field.activity.input'
    _description = 'Product Used on a Field Activity'

    activity_id = fields.Many2one(
        'agriculture.field.activity',
        required=True,
        ondelete='cascade',
        index=True,
    )
    company_id = fields.Many2one(related='activity_id.company_id', store=True)
    currency_id = fields.Many2one(related='activity_id.currency_id')
    # stored, so that the usage reports can group the lines by them
    cycle_id = fields.Many2one(related='activity_id.cycle_id', store=True, index=True)
    crop_id = fields.Many2one(related='activity_id.crop_id', store=True)
    farm_id = fields.Many2one(related='activity_id.farm_id', store=True)
    state = fields.Selection(related='activity_id.state', store=True)
    date = fields.Date(related='activity_id.date_done', string='Used On', store=True)
    product_id = fields.Many2one(
        'product.product',
        required=True,
        ondelete='restrict',
        domain=[('agri_type', 'in', INPUT_TYPES)],
    )
    agri_type = fields.Selection(
        related='product_id.agri_type',
        string='Product Type',
        store=True,
    )
    quantity = fields.Float(required=True, digits='Product Unit')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    tracking = fields.Selection(related='product_id.tracking')
    lot_id = fields.Many2one(
        'stock.lot',
        domain="[('product_id', '=', product_id)]",
    )
    cost = fields.Monetary(
        compute='_compute_cost', store=True,
        help='The cost of the product until the activity is done, then the value that '
             'really left the stock.',
    )
    charged_cost = fields.Monetary(
        copy=False,
        readonly=True,
        help='What was charged to the crop cycle when the activity was completed.',
    )
    move_ids = fields.Many2many('stock.move', copy=False)
    line_id = fields.Many2one('account.analytic.line', copy=False, ondelete='set null')

    @api.depends('product_id', 'quantity', 'activity_id.state', 'charged_cost')
    def _compute_cost(self):
        for line in self:
            if line.activity_id.state == 'done':
                line.cost = line.charged_cost
            else:
                line.cost = (
                    line.product_id.with_company(
                        line.company_id,
                    ).standard_price * line.quantity
                )

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.lot_id.product_id != self.product_id:
            self.lot_id = False

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(line.quantity <= 0 for line in self):
            raise ValidationError(
                self.env._("The quantity used must be greater than zero."),
            )

    def _check_editable(self):
        if any(line.activity_id.state == 'done' for line in self):
            raise UserError(
                self.env._("The products of a completed activity cannot be changed."),
            )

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

    def _consume(self):
        """Take the products out of the farm warehouse; one that is not kept in stock is charged at its cost."""
        for line in self:
            activity, product = line.activity_id, line.product_id
            if product.is_storable and product.tracking in ('lot', 'serial') and not line.lot_id:
                raise UserError(self.env._("Choose the lot of %s first.", product.display_name))
            cycle = activity.cycle_id
            label = f"{activity.name}: {product.display_name}"
            # sudo: farm users have no inventory rights, access to the activity was checked in action_done()
            helper = self.env['agriculture.helper'].sudo().with_company(line.company_id)
            extra = {'agri_activity_id': activity.id}
            if product.is_storable:
                moves = helper.consume(
                    product.sudo(), line.quantity, cycle.farm_id.sudo().warehouse_id, cycle.name, label,
                    lot=line.lot_id.sudo(), extra=extra, analytic=cycle.analytic_account_id.sudo(), category='input')
                line.sudo().move_ids = moves
                line.charged_cost = -sum(moves.analytic_account_line_ids.mapped('amount'))
            else:
                line.charged_cost = line.cost
            if not product.is_storable and line.charged_cost:
                line.sudo().line_id = helper.post_line(
                    cycle.analytic_account_id.sudo(), label, -line.charged_cost, fields.Date.context_today(line),
                    line.company_id, category='input', extra=extra)

    def _give_back(self):
        helper = self.env['agriculture.helper'].sudo()
        for line in self.sudo():
            if line.move_ids:
                helper.with_company(line.company_id).unconsume(
                    line.move_ids, self.env._("Reopened: %s", line.activity_id.name))
            line.line_id.unlink()


class StockMove(models.Model):
    _inherit = 'stock.move'

    agri_activity_id = fields.Many2one(
        'agriculture.field.activity',
        string='Field Activity',
        copy=False,
        index='btree_not_null',
    )


class AccountAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    agri_activity_id = fields.Many2one(
        'agriculture.field.activity',
        string='Field Activity',
        copy=False,
        index='btree_not_null',
    )


class AgricultureCropCycle(models.Model):
    _inherit = 'agriculture.crop.cycle'

    field_activity_ids = fields.One2many(
        'agriculture.field.activity',
        'cycle_id',
        string='Field Activities',
    )
    field_activity_count = fields.Integer(compute='_compute_field_activity_count')

    @api.depends('field_activity_ids')
    def _compute_field_activity_count(self):
        for cycle in self:
            cycle.field_activity_count = len(cycle.field_activity_ids)

    def _get_open_activities(self):
        return self.field_activity_ids.filtered(
            lambda activity: activity.state in OPEN_STATES,
        )

    def _check_can_close(self):
        res = super()._check_can_close()
        activities = self._get_open_activities()
        if activities:
            raise UserError(
                self.env._(
                    "Complete or cancel the open field activities of %(cycle)s first: "
                    "%(activities)s.",
                    cycle=self.name,
                    activities=', '.join(activities.mapped('name')),
                ),
            )
        return res

    def action_cancel(self):
        self.filtered(
            lambda c: c.state in ('draft', 'confirmed'),
        )._get_open_activities().action_cancel()
        return super().action_cancel()

    def action_view_field_activities(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Field Activities"),
            'res_model': 'agriculture.field.activity',
            'view_mode': 'list,calendar,form',
            'domain': [('cycle_id', '=', self.id)],
            'context': {'default_cycle_id': self.id},
        }
