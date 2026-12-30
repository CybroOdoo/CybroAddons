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
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
import math

from odoo import api, fields, models
from odoo.exceptions import UserError

from .cold_chain_tools import DESTRUCTION_METHODS


class PharmaColdExcursion(models.Model):
    """Temperature excursion event triggering quality deviation and partial stock quarantine."""
    _name = 'pharma.cold.excursion'
    _description = 'Cold Chain Temperature Excursion'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'pharma.workflow.mixin']
    _order = 'started_on desc, id desc'

    name = fields.Char(
        string='Excursion ID',
        default='New',
        copy=False,
        readonly=True,
        tracking=True,
    )
    point_id = fields.Many2one(
        comodel_name='pharma.cold.monitoring.point',
        string='Monitoring Point',
        required=True,
        ondelete='restrict',
        tracking=True,
    )
    location_id = fields.Many2one(
        comodel_name='stock.location',
        string='Affected Location',
        related='point_id.location_id',
        store=True,
        readonly=True,
    )
    scope = fields.Selection(
        selection=[
            ('storage', 'Storage Facility'),
            ('transit', 'Transit / Shipment'),
            ('receipt', 'Customer Receipt'),
        ],
        default='storage',
        required=True,
        tracking=True,
    )
    started_on = fields.Datetime(
        string='Excursion Start',
        required=True,
        tracking=True,
    )
    ended_on = fields.Datetime(
        string='Excursion End',
        tracking=True,
    )
    duration_minutes = fields.Float(
        string='Duration (Minutes)',
        compute='_compute_duration',
        store=True,
        digits=(7, 1),
    )
    max_temp = fields.Float(
        string='Max Temp (°C)',
        digits=(5, 2),
        tracking=True,
        help='Highest temperature reached during this excursion.',
    )
    min_temp = fields.Float(
        string='Min Temp (°C)',
        digits=(5, 2),
        tracking=True,
        help='Lowest temperature reached during this excursion.',
    )
    limit_min = fields.Float(
        string='Lower Limit (°C)',
        digits=(5, 2),
        readonly=True,
    )
    limit_max = fields.Float(
        string='Upper Limit (°C)',
        digits=(5, 2),
        readonly=True,
    )
    minutes_allowed = fields.Integer(
        string='Allowed Tolerance (Mins)',
        readonly=True,
    )
    state = fields.Selection(
        selection=[
            ('open', 'Open'),
            ('under_investigation', 'Under Investigation'),
            ('partially_released', 'Partially Resolved'),
            ('released', 'QA Released'),
            ('rejected', 'QA Rejected'),
        ],
        string='Status',
        default='open',
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    deviation_id = fields.Many2one(
        comodel_name='pharma.deviation',
        string='Deviation Record',
        copy=False,
        tracking=True,
    )
    picking_id = fields.Many2one(
        comodel_name='stock.picking',
        string='Shipment / Transfer',
        index=True,
        ondelete='set null',
        tracking=True,
        help='Linked delivery order or shipment when excursion occurred during transit.',
    )
    mkt_temp = fields.Float(
        string='Mean Kinetic Temp (°C)',
        compute='_compute_mkt_temp',
        store=True,
        digits=(5, 2),
        help='Haynes Mean Kinetic Temperature computed from readings during this excursion.',
    )
    hold_line_ids = fields.One2many(
        comodel_name='pharma.cold.hold.line',
        inverse_name='excursion_id',
        string='Held Stock Lines',
    )
    hold_lines_count = fields.Integer(
        string='Held Stock Count',
        compute='_compute_hold_lines_count',
    )
    needs_hold_location = fields.Boolean(
        string='Needs Hold Area',
        default=False,
        copy=False,
        help='True when affected stock could not be moved because no Temperature Hold location was configured.',
    )
    stability_note = fields.Text(
        string='QA Stability Assessment',
        tracking=True,
        help='QA rationale and stability data evaluation determining whether the product is safe for release or must be rejected.',
    )
    disposition = fields.Selection(
        selection=[
            ('release', 'Release Affected Stock'),
            ('partial', 'Partial (Released & Rejected)'),
            ('reject', 'Reject & Segregate Stock'),
        ],
        string='QA Disposition',
        readonly=True,
        tracking=True,
    )
    company_id = fields.Many2one(
        comodel_name='res.company',
        string='Company',
        related='point_id.company_id',
        store=True,
        readonly=True,
    )
    reading_ids = fields.One2many(
        comodel_name='pharma.temperature.reading',
        inverse_name='excursion_id',
        string='Associated Readings',
    )
    has_rejected_stock = fields.Boolean(
        compute='_compute_has_rejected_stock',
    )
    destroyed = fields.Boolean(
        readonly=True,
        copy=False,
        tracking=True,
        help='True once all rejected stock from this excursion has been destroyed to Inventory Adjustment.',
    )
    destruction_date = fields.Date(
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_method = fields.Selection(
        selection=DESTRUCTION_METHODS,
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_witness_id = fields.Many2one(
        comodel_name='res.users',
        readonly=True,
        copy=False,
        tracking=True,
    )
    destruction_certificate = fields.Binary(
        attachment=True,
        readonly=True,
        copy=False,
    )
    destruction_certificate_filename = fields.Char(
        readonly=True,
        copy=False,
    )
    destruction_picking_ids = fields.Many2many(
        comodel_name='stock.picking',
        relation='pharma_cold_excursion_destruction_rel',
        column1='excursion_id',
        column2='picking_id',
        string='Destruction Transfers',
        readonly=True,
        copy=False,
    )
    destruction_picking_count = fields.Integer(
        string='Destruction Transfers Count',
        compute='_compute_destruction_picking_count',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('pharma.cold.excursion') or 'EXC-NEW'
        return super().create(vals_list)

    @api.depends('started_on', 'ended_on')
    def _compute_duration(self):
        for rec in self:
            if rec.started_on and rec.ended_on:
                rec.duration_minutes = (rec.ended_on - rec.started_on).total_seconds() / 60.0
            elif rec.started_on:
                rec.duration_minutes = (fields.Datetime.now() - rec.started_on).total_seconds() / 60.0
            else:
                rec.duration_minutes = 0.0

    @api.depends('reading_ids', 'reading_ids.value')
    def _compute_mkt_temp(self):
        for rec in self:
            temps = [r.value for r in rec.reading_ids if r.value is not False and r.value is not None]
            if not temps:
                rec.mkt_temp = rec.max_temp if (rec.max_temp is not False and rec.max_temp is not None) else 0.0
                continue
            tk_list = [t + 273.15 for t in temps if (t + 273.15) > 0]
            if not tk_list:
                rec.mkt_temp = 0.0
                continue
            dhr = 10000.0  # activation energy / R
            try:
                sum_exp = sum(math.exp(-dhr / tk) for tk in tk_list) / len(tk_list)
                if sum_exp <= 0:
                    rec.mkt_temp = 0.0
                else:
                    mkt_k = dhr / (-math.log(sum_exp))
                    rec.mkt_temp = round(mkt_k - 273.15, 2)
            except (ValueError, ZeroDivisionError, OverflowError):
                rec.mkt_temp = 0.0

    @api.depends('hold_line_ids')
    def _compute_hold_lines_count(self):
        for rec in self:
            rec.hold_lines_count = len(rec.hold_line_ids)

    def _is_product_temp_violated(self, product):
        """Return True if this excursion's min/max temperatures breach the product's permitted limits."""
        limits = product._pharma_temp_limits()
        p_min = limits.get('temp_min')
        p_max = limits.get('temp_max')
        if p_min is False or p_max is False or p_min is None or p_max is None:
            return False
        if self.max_temp is not False and self.max_temp is not None and self.max_temp > p_max:
            return True
        if self.min_temp is not False and self.min_temp is not None and self.min_temp < p_min:
            return True
        return False

    def _resolve_hold_destination(self, product, source_location):
        """Resolve the Temperature Hold destination location for a product and source location."""
        company = self.company_id or self.env.company
        storage_cat = product.storage_category_id or source_location.storage_category_id
        return (
            storage_cat.pharma_hold_location_id
            or company.pharma_temperature_hold_location_id
            or self.env['stock.location'].search([
                ('pharma_is_temperature_hold', '=', True),
                ('company_id', 'in', [company.id, False]),
                ('usage', '=', 'internal'),
            ], limit=1)
        )

    def action_open_hold_location_wizard(self):
        """Open popup wizard to select or create a Temperature Hold location for this excursion."""
        self.ensure_one()
        return {
            'name': self.env._('Select or Create Temperature Hold Area'),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.cold.hold.location.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_excursion_id': self.id},
        }

    def _quarantine_lot_to_hold(self, product, lot, quantity, source_location, package=False, owner=False):
        """Create a hold line and transfer the affected lot/package/owner quantity to Temperature Hold."""
        if not lot or quantity <= 0 or not source_location:
            return
        package_rec = package or self.env['stock.package']
        owner_rec = owner or self.env['res.partner']
        existing_line = self.hold_line_ids.filtered(
            lambda line: (
                line.state == 'held'
                and line.lot_id == lot
                and line.product_id == product
                and line.source_location_id == source_location
                and line.package_id == package_rec
                and line.owner_id == owner_rec
            )
        )
        if existing_line:
            return

        hold_dest = self._resolve_hold_destination(product, source_location)
        if not hold_dest:
            self.needs_hold_location = True
            self.message_post(body=self.env._(
                "WARNING: No Temperature Hold location configured! Affected stock (%(prod)s, Lot %(lot)s) "
                "could not be moved automatically. Please configure a hold location in Settings.",
                prod=product.display_name, lot=lot.name or 'N/A',
            ))
            return

        hold_line = self.env['pharma.cold.hold.line'].create({
            'excursion_id': self.id,
            'product_id': product.id,
            'lot_id': lot.id,
            'package_id': package_rec.id if package_rec else False,
            'owner_id': owner_rec.id if owner_rec else False,
            'quantity': quantity,
            'source_location_id': source_location.id,
            'hold_location_id': hold_dest.id,
            'state': 'held',
        })
        hold_line._execute_hold_transfer()
        self._sync_state_from_hold_lines()

    @staticmethod
    def _is_sublocation_in_excursion_scope(subloc, root_loc):
        """Return True if subloc shares root_loc's storage class (or has none) along the path up to root_loc."""
        root_cat = root_loc.storage_category_id
        cur = subloc
        while cur and cur != root_loc:
            if cur.storage_category_id and cur.storage_category_id != root_cat:
                return False
            cur = cur.location_id
        return True

    def action_quarantine_affected_stock(self):
        """Identify affected lots in the location or delivery picking and move them to Temperature Hold."""
        self.ensure_one()
        self.needs_hold_location = False
        if self.picking_id:
            picking = self.picking_id
            grouped = {}
            moves_to_unreserve = self.env['stock.move']
            missing_hold_moves = self.env['stock.move']
            for line in picking.move_line_ids:
                if not line.lot_id or line.quantity <= 0 or not self._is_product_temp_violated(line.product_id):
                    continue
                src_loc = line.location_dest_id if picking.state == 'done' else line.location_id
                if src_loc.usage not in ('internal', 'transit'):
                    continue
                pkg = line.result_package_id if picking.state == 'done' else line.package_id
                if not self._resolve_hold_destination(line.product_id, src_loc):
                    # Keep the stock reserved on this blocked delivery until a hold
                    # location is chosen, so no other delivery can take it.
                    missing_hold_moves |= line.move_id
                qty = line.product_uom_id._compute_quantity(line.quantity, line.product_id.uom_id)
                key = (line.product_id, line.lot_id, src_loc, pkg, line.owner_id)
                grouped[key] = grouped.get(key, 0.0) + qty
                moves_to_unreserve |= line.move_id
            moves_to_unreserve -= missing_hold_moves
            if picking.state != 'done' and moves_to_unreserve:
                moves_to_unreserve._do_unreserve()
            for (product, lot, source_loc, pkg, owner), quantity in grouped.items():
                self._quarantine_lot_to_hold(
                    product, lot, quantity, source_loc, package=pkg, owner=owner,
                )
            if self.needs_hold_location:
                return self.action_open_hold_location_wizard()
            return

        loc = self.location_id
        if not loc:
            return

        quants = self.env['stock.quant'].search([
            ('location_id', 'child_of', loc.id),
            ('location_id.pharma_is_temperature_hold', '=', False),
            ('quantity', '>', 0),
        ])
        for quant in quants:
            if (
                self._is_sublocation_in_excursion_scope(quant.location_id, loc)
                and self._is_product_temp_violated(quant.product_id)
            ):
                self._quarantine_lot_to_hold(
                    quant.product_id, quant.lot_id, quant.quantity, quant.location_id,
                    package=quant.package_id, owner=quant.owner_id,
                )
        if self.needs_hold_location:
            return self.action_open_hold_location_wizard()

    def action_open_deviation(self):
        """Creates a linked pharma.deviation record in the CAPA & Deviations module."""
        self.ensure_one()
        if self.deviation_id:
            return

        desc = (
            f"Temperature excursion detected at monitoring point '{self.point_id.name}' ({self.point_id.code}).\n"
            f"Scope: {dict(self._fields['scope'].selection).get(self.scope, self.scope)}\n"
            f"Started On: {self.started_on}\n"
            f"Peak Range: {self.min_temp}°C to {self.max_temp}°C (Permitted: {self.limit_min}°C to {self.limit_max}°C)\n"
            f"Affected Location: {self.location_id.complete_name}\n"
            f"Stock Placed on Temperature Hold: {len(self.hold_line_ids)} line(s)."
        )

        first_lot = self.hold_line_ids[0].lot_id if len(self.hold_line_ids) == 1 else False

        dev = self.env['pharma.deviation'].create({
            'stage': 'storage' if self.scope == 'storage' else 'transport',
            'classification': 'major',
            'root_cause_category': 'environment',
            'description': desc,
            'immediate_action': 'Quarantined affected stock to Temperature Hold location outside active picking.',
            'cold_excursion_id': self.id,
            'lot_id': first_lot.id if first_lot else False,
        })
        self.deviation_id = dev.id
        self.state = 'under_investigation'
        self.message_post(body=self.env._(
            "GMP Deviation %(dev)s automatically raised for this excursion.",
            dev=dev.name
        ))

    def action_view_deviation(self):
        """Opens the specific linked GMP Deviation form view."""
        self.ensure_one()
        if not self.deviation_id:
            return {'type': 'ir.actions.act_window_close'}
        action = self.env["ir.actions.actions"]._for_xml_id("pharma_capa_deviation.pharma_deviation_action")
        action['views'] = [(self.env.ref('pharma_capa_deviation.pharma_deviation_form').id, 'form')]
        action['res_id'] = self.deviation_id.id
        return action

    def _sync_state_from_hold_lines(self):
        """Update excursion state/disposition from hold line states; keeps open while lines remain held."""
        for rec in self:
            lines = rec.hold_line_ids
            if not lines:
                continue
            if lines.filtered(lambda line: line.state == 'held'):
                if rec.state not in ('open', 'under_investigation') or rec.disposition:
                    rec.sudo().write({'state': 'under_investigation', 'disposition': False})
                continue
            states = set(lines.mapped('state'))
            if states == {'released'}:
                new_state, new_disp = 'released', 'release'
            elif states == {'rejected'}:
                new_state, new_disp = 'rejected', 'reject'
            else:
                new_state, new_disp = 'partially_released', 'partial'
            rec.sudo().write({'state': new_state, 'disposition': new_disp})
            if rec.picking_id and 'released' in states:
                other_active = rec.picking_id.pharma_excursion_ids.filtered(
                    lambda e: e.id != rec.id and e.state in ('open', 'under_investigation')
                )
                if not other_active:
                    rec.picking_id.sudo().pharma_transit_state = 'delivered_verified'

    def action_qa_release(self):
        """QA disposition: releases remaining held stock back to its original storage location."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA personnel can release cold chain stock.")
        )
        if not self.stability_note:
            raise UserError(self.env._(
                "Please enter a QA Stability Assessment note before releasing affected stock."
            ))

        held_lines = self.hold_line_ids.filtered(lambda line: line.state == 'held')
        for line in held_lines:
            line._execute_release_transfer()

        if held_lines:
            self._sync_state_from_hold_lines()
        else:
            self.sudo().write({'state': 'released', 'disposition': 'release'})
            if self.picking_id:
                other_active = self.picking_id.pharma_excursion_ids.filtered(
                    lambda e: e.id != self.id and e.state in ('open', 'under_investigation')
                )
                if not other_active:
                    self.picking_id.sudo().pharma_transit_state = 'delivered_verified'
        self.message_post(body=self.env._(
            "QA released affected stock back to active inventory based on stability assessment."
        ))

    @api.depends('hold_line_ids', 'hold_line_ids.state', 'state')
    def _compute_has_rejected_stock(self):
        for rec in self:
            rec.has_rejected_stock = bool(
                rec.hold_line_ids.filtered(lambda line: line.state == 'rejected')
                or rec.state == 'rejected'
            )

    @api.depends('destruction_picking_ids')
    def _compute_destruction_picking_count(self):
        for rec in self:
            rec.destruction_picking_count = len(rec.destruction_picking_ids)

    def action_view_destruction_pickings(self):
        """Open destruction transfer(s) created for this excursion."""
        self.ensure_one()
        pickings = self.destruction_picking_ids
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Destruction Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
        }
        if len(pickings) == 1:
            action.update({'view_mode': 'form', 'res_id': pickings.id})
        return action

    def action_open_destruction_wizard(self):
        """Open the Destruction wizard pre-populated with rejected stock in the Rejected Location."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA personnel can initiate controlled pharmaceutical destruction."),
        )
        if self.destroyed:
            raise UserError(self.env._("Excursion %s has already been destroyed.", self.name))

        rejected_lines = self.hold_line_ids.filtered(lambda entry: entry.state == 'rejected')
        if not rejected_lines:
            raise UserError(self.env._(
                "Destruction applies only to excursions with rejected stock."
            ))

        company = self.company_id or self.env.company
        Quant = self.env['stock.quant'].sudo()
        grouped = {}
        for line in rejected_lines:
            rejected_loc = line.release_picking_id.location_dest_id or company.pharma_rejected_location_id
            if not rejected_loc:
                continue
            key = (line.product_id, line.lot_id, rejected_loc, line.package_id, line.owner_id)
            grouped[key] = grouped.get(key, 0.0) + line.quantity

        wizard_lines = []
        for (product, lot, rejected_loc, package, owner), rejected_qty in grouped.items():
            on_hand = Quant._get_available_quantity(
                product, rejected_loc,
                lot_id=lot,
                package_id=package or None,
                owner_id=owner or None,
                strict=True,
            )
            avail = min(rejected_qty, max(0.0, on_hand))
            if product.uom_id.compare(avail, 0.0) > 0:
                wizard_lines.append((0, 0, {
                    'product_id': product.id,
                    'lot_id': lot.id,
                    'package_id': package.id if package else False,
                    'owner_id': owner.id if owner else False,
                    'location_id': rejected_loc.id,
                    'available_qty': avail,
                    'quantity': avail,
                }))

        if not wizard_lines:
            raise UserError(self.env._(
                "No rejected stock from excursion %s remains available in the Rejected Location.",
                self.name,
            ))

        wizard = self.env['pharma.cold.destruction.wizard'].create({
            'excursion_id': self.id,
            'company_id': company.id,
            'line_ids': wizard_lines,
        })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Controlled Destruction'),
            'res_model': 'pharma.cold.destruction.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_qa_reject(self):
        """QA disposition: permanently rejects remaining held stock to the company's Rejected Location."""
        self.ensure_one()
        self._check_pharma_group(
            'pharmaceutical_base.group_pharma_role_qa',
            self.env._("Only QA personnel can reject cold chain stock.")
        )
        if not self.stability_note:
            raise UserError(self.env._(
                "Please enter a QA Stability Assessment note before rejecting affected stock."
            ))

        company = self.company_id or self.env.company
        rejected_dest = company.pharma_rejected_location_id
        if not rejected_dest:
            raise UserError(self.env._(
                "No Rejected Location configured for %(company)s! Configure one under Settings > Pharmaceutical ERP.",
                company=company.name
            ))

        held_lines = self.hold_line_ids.filtered(lambda line: line.state == 'held')
        for line in held_lines:
            line._execute_reject_transfer(rejected_dest)

        if held_lines:
            self._sync_state_from_hold_lines()
        else:
            self.sudo().write({'state': 'rejected', 'disposition': 'reject'})
        if self.picking_id:
            self.picking_id.message_post(body=self.env._(
                "Cold Chain Excursion %(exc)s was REJECTED by QA. Affected shipment units quarantined to %(dest)s.",
                exc=self.name, dest=rejected_dest.complete_name
            ))
        self.message_post(body=self.env._(
            "QA rejected affected stock. Quarantined stock moved to Rejected Location %(dest)s.",
            dest=rejected_dest.complete_name
        ))

