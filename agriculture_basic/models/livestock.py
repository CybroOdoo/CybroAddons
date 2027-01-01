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

SPECIES = [
    ('poultry', 'Poultry'),
    ('cattle', 'Cattle'),
    ('goat', 'Goat'),
    ('sheep', 'Sheep'),
    ('pig', 'Pig'),
]


class AgricultureShed(models.Model):
    """#120 Sheds and pens."""
    _name = 'agriculture.shed'
    _description = 'Shed / Pen'
    _order = 'farm_id, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    farm_id = fields.Many2one('agriculture.farm', required=True, index=True, ondelete='restrict')
    company_id = fields.Many2one(related='farm_id.company_id', store=True, precompute=True)
    capacity = fields.Integer(help='How many animals the shed holds.')
    flock_ids = fields.One2many('agriculture.flock', 'shed_id', string='Batches')
    notes = fields.Text()

    @api.constrains('capacity')
    def _check_capacity(self):
        if any(shed.capacity < 0 for shed in self):
            raise ValidationError(self.env._("The capacity of a shed cannot be negative."))


class AgricultureBreed(models.Model):
    """#121 Breeds master."""
    _name = 'agriculture.breed'
    _description = 'Breed'
    _order = 'species, name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    species = fields.Selection(SPECIES, required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    _name_species_uniq = models.Constraint(
        'unique(name, species, company_id)', 'This breed already exists for the species.')


class AnimalPurpose(models.Model):
    """What an animal is kept for (milk, meat, breeding ...). An animal can have several."""
    _name = 'agriculture.animal.purpose'
    _description = 'Animal Purpose (Kept For)'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer()
    is_milk = fields.Boolean(
        string='Gives Milk',
        help='Female animals kept for this purpose get the Milk tab and can have their milk yield recorded.')
    is_breeding = fields.Boolean(
        string='Breeding',
        help='Animals kept for this purpose get the Breeding tab (matings, pregnancy checks and calvings). '
             'Without a breeding purpose the tab is hidden.')

    _name_unique = models.Constraint('unique(name)', 'This purpose already exists.')


class AgricultureFlock(models.Model):
    """#122 Livestock batch (a flock or herd of one species) with its costs."""
    _name = 'agriculture.flock'
    _description = 'Livestock Batch'
    _inherit = ['mail.thread', 'agriculture.analytic.mixin']
    _order = 'start_date desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    state = fields.Selection(
        [('draft', 'Draft'), ('running', 'Running'), ('closed', 'Closed')],
        default='draft', required=True, tracking=True, copy=False)
    farm_id = fields.Many2one('agriculture.farm', required=True, tracking=True, index=True)
    company_id = fields.Many2one(related='farm_id.company_id', store=True, precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    shed_id = fields.Many2one('agriculture.shed', domain="[('farm_id', '=', farm_id)]", tracking=True)
    species = fields.Selection(SPECIES, required=True, tracking=True)
    breed_id = fields.Many2one('agriculture.breed', domain="[('species', '=', species)]")
    purpose_ids = fields.Many2many('agriculture.animal.purpose')
    start_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    end_date = fields.Date(readonly=True, copy=False)
    initial_count = fields.Integer(
        string='Animals at Start',
        help='Animals already on the farm when the batch starts. '
             'Animals that arrive later are entered as receipts.'
    )
    notes = fields.Html()

    receipt_ids = fields.One2many('agriculture.flock.receipt', 'flock_id', string='Receipts')
    input_ids = fields.One2many('agriculture.flock.input', 'flock_id', string='Feed and Medicine')
    mortality_ids = fields.One2many('agriculture.flock.mortality', 'flock_id')
    production_ids = fields.One2many('agriculture.flock.production', 'flock_id')
    sample_ids = fields.One2many('agriculture.flock.sample', 'flock_id', string='Weight Samples')
    animal_ids = fields.One2many('agriculture.animal', 'flock_id', string='Animals')

    received_qty = fields.Integer(compute='_compute_counts', string='Received')
    mortality_qty = fields.Integer(compute='_compute_counts', string='Dead')
    current_count = fields.Integer(compute='_compute_counts', string='Animals Now')
    mortality_rate = fields.Float(compute='_compute_counts', string='Mortality (%)', digits=(5, 2))
    produced_qty = fields.Float(compute='_compute_produced', string='Produced')
    cost_per_head = fields.Monetary(compute='_compute_unit_cost', currency_field='currency_id')
    cost_per_unit = fields.Monetary(
        compute='_compute_unit_cost', currency_field='currency_id', string='Cost per Unit Produced')
    avg_weight = fields.Float(compute='_compute_growth', string='Average Weight (kg)', digits=(10, 3))
    daily_gain = fields.Float(compute='_compute_growth', string='Daily Gain (kg/day)', digits=(10, 3))

    # ------------------------------------------------------------ computes
    @api.depends('initial_count', 'receipt_ids.quantity', 'mortality_ids.quantity')
    def _compute_counts(self):
        for flock in self:
            flock.received_qty = sum(flock.receipt_ids.mapped('quantity'))
            flock.mortality_qty = sum(flock.mortality_ids.mapped('quantity'))
            total = flock.initial_count + flock.received_qty
            flock.current_count = total - flock.mortality_qty
            flock.mortality_rate = 100.0 * flock.mortality_qty / total if total else 0.0

    @api.depends('production_ids.quantity', 'production_ids.state')
    def _compute_produced(self):
        for flock in self:
            flock.produced_qty = sum(
                flock.production_ids.filtered(lambda record: record.state == 'done').mapped('quantity'))

    @api.depends('analytic_account_id', 'current_count', 'produced_qty')
    def _compute_unit_cost(self):
        totals = self.env['account.analytic.line']._agri_totals(self.analytic_account_id)
        for flock in self:
            cost = totals.get(flock.analytic_account_id, (0.0, 0.0))[0]
            flock.cost_per_head = cost / flock.current_count if flock.current_count > 0 else 0.0
            flock.cost_per_unit = cost / flock.produced_qty if flock.produced_qty else 0.0

    @api.depends('sample_ids.date', 'sample_ids.average_weight')
    def _compute_growth(self):
        for flock in self:
            samples = flock.sample_ids.sorted('date')
            flock.avg_weight = samples[-1].average_weight if samples else 0.0
            days = (samples[-1].date - samples[0].date).days if len(samples) > 1 else 0
            flock.daily_gain = (samples[-1].average_weight - samples[0].average_weight) / days if days else 0.0

    # ------------------------------------------------------------ onchange and constraints
    @api.onchange('farm_id')
    def _onchange_farm_id(self):
        if self.shed_id and self.shed_id.farm_id != self.farm_id:
            self.shed_id = False

    @api.onchange('species')
    def _onchange_species(self):
        if self.breed_id and self.breed_id.species != self.species:
            self.breed_id = False

    @api.constrains('shed_id', 'farm_id')
    def _check_shed_farm(self):
        for flock in self.filtered('shed_id'):
            if flock.shed_id.farm_id != flock.farm_id:
                raise ValidationError(self.env._("Shed %(shed)s does not belong to farm %(farm)s.",
                                                 shed=flock.shed_id.name, farm=flock.farm_id.name))

    @api.constrains('initial_count')
    def _check_initial_count(self):
        if any(flock.initial_count < 0 for flock in self):
            raise ValidationError(self.env._("The number of animals cannot be negative."))

    # ------------------------------------------------------------ CRUD
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['agriculture.helper'].next_name(
                    'agriculture.flock', self.env['agriculture.farm'].browse(vals.get('farm_id')).short_code)
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_not_draft(self):
        if any(flock.state != 'draft' for flock in self):
            raise UserError(self.env._("Only draft batches can be deleted."))

    # ------------------------------------------------------------ lifecycle
    def action_start(self):
        for flock in self.filtered(lambda f: f.state == 'draft'):
            flock._create_analytic_account(label=f"{flock.name} - {dict(SPECIES)[flock.species]}")
            flock.state = 'running'
        return True

    def action_close(self):
        for flock in self.filtered(lambda f: f.state == 'running'):
            if any(record.state == 'draft' for records in (flock.input_ids, flock.production_ids) for record in records):
                raise UserError(self.env._(
                    "Validate or delete the draft feed, medicine and production records of %s first.", flock.name))
            flock.write({'state': 'closed', 'end_date': fields.Date.context_today(flock)})
        return True


class AgricultureFlockRecord(models.AbstractModel):
    """What every record of a batch has in common."""
    _name = 'agriculture.flock.record'
    _description = 'Livestock Batch Record'
    _order = 'date desc, id desc'

    flock_id = fields.Many2one('agriculture.flock', string='Batch', required=True, ondelete='cascade', index=True)
    farm_id = fields.Many2one(related='flock_id.farm_id', store=True)
    company_id = fields.Many2one(related='flock_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Date(required=True, default=fields.Date.context_today)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if any(record.flock_id.state == 'closed' for record in records):
            raise UserError(self.env._("The batch is closed: no records can be added to it."))
        return records


class AgricultureFlockReceipt(models.Model):
    """#134 Chicks or animals received into a batch (for example from a hatchery)."""
    _name = 'agriculture.flock.receipt'
    _description = 'Livestock Receipt'
    _inherit = ['agriculture.flock.record']

    partner_id = fields.Many2one('res.partner', string='Supplier / Hatchery')
    quantity = fields.Integer(required=True)
    note = fields.Char()

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(record.quantity <= 0 for record in self):
            raise ValidationError(self.env._("The quantity received must be greater than zero."))


class AgricultureFlockStockRecord(models.AbstractModel):
    """A record of a batch that moves stock when it is validated, and is read-only from then on."""
    _name = 'agriculture.flock.stock.record'
    _description = 'Livestock Batch Record with Stock'
    _inherit = ['agriculture.flock.record']

    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Done')], string='Status', default='draft', required=True, readonly=True,
        copy=False, index=True)

    def _update_stock(self):
        """Move the stock of one record that is being validated."""
        raise NotImplementedError

    def _undo_stock(self):
        """Take back what _update_stock() did."""
        raise NotImplementedError

    def _check_flock_running(self):
        for record in self:
            if record.flock_id.state != 'running':
                raise UserError(self.env._("Batch %s must be running.", record.flock_id.name))

    def action_done(self):
        self.check_access('write')
        records = self.filtered(lambda record: record.state == 'draft')
        records._check_flock_running()
        for record in records:
            record._update_stock()
            record.state = 'done'
        return True

    def action_draft(self):
        """Correct a validated record: its stock and cost are taken back first."""
        if not self.env.user.has_group('agriculture_basic.group_agri_manager'):
            raise UserError(self.env._("Only a Farm Manager can set a validated record back to draft."))
        records = self.filtered(lambda record: record.state == 'done')
        records._check_flock_running()
        for record in records.with_context(agri_reopen=True):
            record._undo_stock()
            record.state = 'draft'
        return True

    def write(self, vals):
        if not self.env.context.get('agri_reopen') and any(record.state == 'done' for record in self):
            raise UserError(self.env._("A validated record cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(record.state == 'done' for record in self):
            raise UserError(self.env._("A validated record cannot be deleted. Set it back to draft first."))


class AgricultureFlockInput(models.Model):
    """Feed and medicine given to a batch. Confirming the log uses the stock up and charges its cost
    to the batch."""
    _name = 'agriculture.flock.input'
    _description = 'Flock Feed / Medicine Log'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(copy=False, readonly=True, default='New')
    flock_id = fields.Many2one('agriculture.flock', required=True, domain="[('state', '=', 'running')]")
    farm_id = fields.Many2one(related='flock_id.farm_id', store=True)
    company_id = fields.Many2one(related='flock_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Date(required=True, default=fields.Date.context_today)
    category = fields.Selection(
        [('feed', 'Feed'), ('medicine', 'Medicine / Vaccine')],
        default='feed', required=True
    )
    product_id = fields.Many2one('product.product', required=True,
                                 domain="[('agri_type', '=', category)]",
                                 help='Feed offers the products of type Feed, Medicine / Vaccine offers the products '
                                      'of type Medicine.')
    qty = fields.Float(
        string='Quantity',
        required=True,
        default=1.0,
        digits='Product Unit'
    )
    uom_id = fields.Many2one('uom.uom', string='Unit of Measure', compute='_compute_uom', store=True, readonly=False,
                             precompute=True, help="The unit the quantity is given in; the product's own unit by default.")
    product_qty = fields.Float('Quantity in Product Unit', compute='_compute_product_qty', store=True,
                               digits='Product Unit', help="The quantity in the unit of the product: what is taken from stock "
                                                           "and what the cost is worked out on.")
    headcount = fields.Integer(help='How many animals this feeding or treatment was for.')
    feeding_method = fields.Selection([
        ('hand', 'By hand'), ('feeder', 'Feeder / trough'), ('automatic', 'Automatic system'),
        ('water', 'In drinking water'), ('injection', 'Injection'), ('other', 'Other')])
    species = fields.Selection(related='flock_id.species')

    extra_cost = fields.Monetary(help='Extra cost for this entry (e.g. veterinarian visit).')
    cost = fields.Monetary(string='Charged Cost', readonly=True, copy=False)
    cost_shown = fields.Monetary('Cost', compute='_compute_cost_shown', help='Before it is confirmed: the quantity at the '
                                 'cost of the product plus the extra cost. Once done: what it really cost.')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft', required=True, copy=False)
    analytic_line_id = fields.Many2one('account.analytic.line', readonly=True, copy=False)
    move_ids = fields.Many2many('stock.move', copy=False)
    notes = fields.Char()

    # fields that cannot be changed once the log is confirmed (its stock and cost are already booked)
    LOCKED_WHEN_DONE = {'flock_id', 'date', 'category', 'product_id', 'qty', 'uom_id', 'extra_cost'}

    @api.depends('product_id')
    def _compute_uom(self):
        for rec in self:
            if rec.product_id and (not rec.uom_id or not self._uom_compatible(rec.uom_id, rec.product_id.uom_id)):
                rec.uom_id = rec.product_id.uom_id
            elif not rec.product_id:
                rec.uom_id = rec.uom_id

    @api.model
    def _uom_compatible(self, uom, product_uom):
        """True when `uom` can be converted to the unit of the product (same unit family)."""
        return uom == product_uom or uom._has_common_reference(product_uom)

    @api.depends('state', 'cost', 'product_qty', 'product_id.standard_price', 'extra_cost')
    def _compute_cost_shown(self):
        for rec in self:
            if rec.state == 'done':
                rec.cost_shown = abs(rec.cost)
            else:
                rec.cost_shown = abs(rec.product_qty * rec.product_id.standard_price) + abs(rec.extra_cost)

    @api.depends('qty', 'uom_id', 'product_id')
    def _compute_product_qty(self):
        for rec in self:
            if rec.uom_id and rec.product_id and rec.uom_id != rec.product_id.uom_id:
                rec.product_qty = rec.uom_id._compute_quantity(rec.qty, rec.product_id.uom_id, round=False)
            else:
                rec.product_qty = rec.qty

    @api.constrains('uom_id', 'product_id')
    def _check_uom(self):
        for rec in self.filtered(lambda r: r.uom_id and r.product_id):
            if not self._uom_compatible(rec.uom_id, rec.product_id.uom_id):
                raise ValidationError(self.env._(
                    "%(uom)s cannot be used for %(product)s, which is counted in %(product_uom)s.",
                    uom=rec.uom_id.name, product=rec.product_id.display_name, product_uom=rec.product_id.uom_id.name))

    @api.constrains('qty')
    def _check_qty(self):
        if any(rec.qty <= 0 for rec in self):
            raise ValidationError(self.env._("The quantity must be greater than zero."))

    @api.constrains('extra_cost')
    def _check_extra_cost(self):
        if any(rec.extra_cost < 0 for rec in self):
            raise ValidationError(self.env._("The extra cost cannot be negative."))

    @api.onchange('flock_id')
    def _onchange_flock_headcount(self):
        if self.flock_id and not self.headcount:
            self.headcount = self.flock_id.current_count

    @api.onchange('category')
    def _onchange_category(self):
        if self.product_id and self.product_id.agri_type != self.category:
            self.product_id = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('agriculture.flock.input') or 'New'
        records = super().create(vals_list)
        if any(rec.flock_id.state == 'closed' for rec in records):
            raise UserError(
                self.env._("The batch is closed: no records can be added to it.")
            )
        if any(rec.state != 'draft' for rec in records):
            raise UserError(self.env._("The status cannot be changed directly. Use the buttons on the form."))
        return records

    def write(self, vals):
        if 'state' in vals and any(rec.state != vals['state'] for rec in self):
            raise UserError(self.env._("The status cannot be changed directly. Use the buttons on the form."))
        if self.LOCKED_WHEN_DONE & set(vals) and any(rec.state == 'done' for rec in self):
            raise UserError(self.env._("A confirmed log cannot be changed."))
        return super().write(vals)

    def _set_state(self, state, **vals):
        """The only way to change the status. An import or API call cannot use a private method."""
        return super().write({'state': state, **vals})  # pylint: disable=super-method-mismatch

    @api.ondelete(at_uninstall=False)
    def _unlink_except_done(self):
        if any(r.state == 'done' for r in self):
            raise UserError(self.env._("Completed logs cannot be deleted."))

    def action_done(self):
        """Confirm: the stock is used up and the cost is charged to the batch."""
        self.check_access('write')
        # sudo: farm users have no inventory rights; their access to the log was checked above
        helper = self.env['agriculture.helper'].sudo()
        for rec in self.filtered(lambda r: r.state == 'draft'):
            flock = rec.flock_id
            if flock.state != 'running':
                raise UserError(self.env._("Batch %s must be running.", flock.name))
            if not flock.analytic_account_id:
                raise UserError(self.env._("No analytic account to post to. Start the batch first."))
            category = rec.category
            cost = 0.0
            # feed and medicine from stock: Odoo values the quantity and charges it to the batch
            moves = helper.consume(rec.product_id, rec.product_qty, flock.farm_id.warehouse_id, flock.name, rec.name,
                                   analytic=flock.analytic_account_id, category=category)
            if moves:
                cost += abs(sum(moves.mapped('value')))
            else:
                cost += rec.product_qty * rec.product_id.standard_price
            if rec.extra_cost or not moves:
                charged = rec.extra_cost + (0.0 if moves else rec.product_qty * rec.product_id.standard_price)
                if charged:
                    rec.analytic_line_id = helper.post_line(
                        flock.analytic_account_id, f"{rec.category.title()}: {rec.product_id.display_name}",
                        -charged, rec.date, rec.company_id, category=category)
            cost += rec.extra_cost
            rec.sudo().move_ids = moves
            rec._set_state('done', cost=cost)
        return True

    def action_draft(self):
        """Correct a confirmed log: the stock goes back and its cost is taken off the batch."""
        if not self.env.user.has_group('agriculture_basic.group_agri_manager'):
            raise UserError(
                self.env._("Only a Farm Manager can set a confirmed log back to draft.")
            )
        self.check_access('write')
        for rec in self.filtered(lambda r: r.state == 'done').sudo():
            if rec.flock_id.state != 'running':
                raise UserError(
                    self.env._("Batch %s must be running.", rec.flock_id.name)
                )
            if not rec.move_ids and rec.product_id.is_storable:
                raise UserError(
                    self.env._(
                        "The stock moves of %s are not known, so it cannot be undone.",
                        rec.name
                    )
                )
            self.env['agriculture.helper'].sudo().unconsume(
                rec.move_ids, self.env._("Set back to draft: %s", rec.name)
            )
            rec.analytic_line_id.unlink()
            rec._set_state('draft', cost=0.0, move_ids=[(5, 0, 0)])
        return True


class AgricultureFlockMortality(models.Model):
    """#125 Mortality records. The stock follows in animal_death.py."""
    _name = 'agriculture.flock.mortality'
    _description = 'Livestock Mortality'
    _inherit = ['agriculture.flock.record']

    kind = fields.Selection([('death', 'Death'), ('culled', 'Culled')], default='death', required=True)
    quantity = fields.Integer(string='Number', required=True, default=1)
    cause = fields.Char()

    @api.constrains('quantity', 'flock_id')
    def _check_quantity(self):
        for record in self:
            if record.quantity <= 0:
                raise ValidationError(self.env._("The number of dead animals must be greater than zero."))
            if record.flock_id.current_count < 0:
                raise ValidationError(self.env._("More animals died than the batch holds."))


class AgricultureFlockProduction(models.Model):
    """#126 Production records (eggs, milk, meat). Egg collection (#139) is a production record of kind Eggs.

    With a product, validating the record receives the quantity into the farm warehouse."""
    _name = 'agriculture.flock.production'
    _description = 'Livestock Production'
    _inherit = ['agriculture.flock.stock.record']

    kind = fields.Selection(
        [('egg', 'Eggs (pieces)'), ('milk', 'Milk (litres)'), ('meat', 'Meat (kg)'), ('other', 'Other')],
        required=True, default='egg')
    product_id = fields.Many2one(
        'product.product', ondelete='restrict',
        domain="[('agri_type', '=', 'produce'), ('is_storable', '=', True), ('tracking', '!=', 'serial')]",
        help='Its stock goes up when the record is validated. Leave it empty to only note the quantity.')
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    quantity = fields.Float(required=True)
    lot_id = fields.Many2one('stock.lot', readonly=True, copy=False)
    move_id = fields.Many2one('stock.move', readonly=True, copy=False)
    note = fields.Char()

    @api.depends('flock_id', 'kind')
    def _compute_display_name(self):
        kinds = dict(self._fields['kind']._description_selection(self.env))
        for record in self:
            record.display_name = f"{record.flock_id.name or ''} - {kinds.get(record.kind, '')}"

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(record.quantity <= 0 for record in self):
            raise ValidationError(self.env._("The quantity produced must be greater than zero."))

    def _update_stock(self):
        """Receive the produce into the farm warehouse, in a lot of its own when the product is kept by lots."""
        self.ensure_one()
        if not self.product_id:
            return
        # sudo: farm users have no inventory rights, access to the record was checked in action_done()
        record = self.sudo().with_company(self.company_id)
        product, flock = record.product_id, record.flock_id
        if not product.is_storable:
            raise UserError(self.env._("%s must track inventory.", product.display_name))
        if product.tracking == 'serial':
            raise UserError(self.env._("Produce can be tracked by lots, not by serial numbers."))
        helper = record.env['agriculture.helper']
        account = flock.analytic_account_id
        if product.tracking == 'lot':
            record.lot_id = record.env['stock.lot'].create({
                'name': f'{flock.name}/{record.date}/{record.id}', 'product_id': product.id,
                'company_id': record.company_id.id, 'agri_analytic_account_id': account.id})
        record.move_id = helper.receive(
            product, record.quantity, flock.farm_id.warehouse_id, flock.name, record.display_name, lot=record.lot_id,
            extra={'agri_analytic_account_id': account.id, 'agri_category': 'other'})

    def _undo_stock(self):
        self.ensure_one()
        record = self.sudo().with_company(self.company_id)
        move = record.move_id
        if not move:
            return
        available = record.env['stock.quant']._get_available_quantity(
            move.product_id, move.location_dest_id, lot_id=record.lot_id or None)
        if move.product_id.uom_id.compare(available, record.quantity) < 0:
            raise UserError(self.env._(
                "Only %(left)g of the %(quantity)g %(product)s is still in stock, so it cannot be taken back.",
                left=max(available, 0.0), quantity=record.quantity, product=move.product_id.display_name))
        record.env['agriculture.helper']._stock_move(
            move.product_id, record.quantity, move.location_dest_id, move.location_id, move.origin,
            self.env._("Set back to draft: %s", record.display_name), lot=record.lot_id, company=record.company_id,
            extra={'origin_returned_move_id': move.id, 'agri_analytic_account_id': move.agri_analytic_account_id.id,
                   'agri_category': move.agri_category})
        record.write({'move_id': False, 'lot_id': False})


class AgricultureFlockSample(models.Model):
    """#130 Weight sampling: weigh a few animals and note the total."""
    _name = 'agriculture.flock.sample'
    _description = 'Livestock Weight Sample'
    _inherit = ['agriculture.flock.record']

    sample_size = fields.Integer(string='Animals Weighed', required=True)
    total_weight = fields.Float(string='Total Weight (kg)', required=True)
    average_weight = fields.Float(
        string='Average Weight (kg)', compute='_compute_average', store=True, digits=(10, 3))

    @api.depends('sample_size', 'total_weight')
    def _compute_average(self):
        for record in self:
            record.average_weight = record.total_weight / record.sample_size if record.sample_size else 0.0

    @api.constrains('sample_size', 'total_weight')
    def _check_values(self):
        if any(record.sample_size <= 0 or record.total_weight <= 0 for record in self):
            raise ValidationError(self.env._("Enter how many animals you weighed and their total weight."))
