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
import re

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang


class AgricultureHelper(models.AbstractModel):
    """Shared stock and cost helpers used by the agriculture modules."""
    _name = 'agriculture.helper'
    _description = 'Agriculture Shared Helpers'

    @api.model
    def next_name(self, code, *labels):
        """Next number of a sequence with the crop, farm or object name worked in:
        CC/2026/0031 becomes CC/Olives/Home-Farm/2026/0031."""
        number = self.env['ir.sequence'].next_by_code(code) or 'New'
        label = '/'.join(part for part in (self._name_part(text) for text in labels) if part)
        if number == 'New' or not label:
            return number
        prefix, sep, rest = number.partition('/')
        return f"{prefix}/{label}/{rest}" if sep else f"{number}/{label}"

    @api.model
    def _name_part(self, text):
        return re.sub(r'[^\w]+', '-', (text or '').strip()).strip('-')[:15]

    @api.model
    def production_location(self, company=None):
        """Company-specific virtual location produce and by-products come from."""
        return (company or self.env.company)._agri_location('agri_harvest_location_id')

    @api.model
    def consumption_location(self, company=None):
        """Company-specific virtual location the inputs a farm uses up go to."""
        return (company or self.env.company)._agri_location('agri_consumption_location_id')

    @api.model
    def _stock_move(self, product, qty, src, dest, origin, label, lot=None, company=None, extra=None):
        if not product.is_storable or qty <= 0:
            return self.env['stock.move']
        vals = {
            'description_picking': label,
            'product_id': product.id,
            'uom_id': product.uom_id.id,
            'product_uom_qty': qty,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'company_id': (company or self.env.company).id,
            'origin': origin,
        }
        vals.update(extra or {})
        if lot:
            vals['move_line_ids'] = [Command.create({
                'product_id': product.id, 'lot_id': lot.id, 'quantity': qty,
                'uom_id': product.uom_id.id, 'location_id': src.id, 'location_dest_id': dest.id,
            })]
        move = self.env['stock.move'].create(vals)
        move._action_confirm()
        if not lot:
            move._action_assign()
            move.quantity = qty
        move.picked = True
        move._action_done()
        return move

    @api.model
    def consume(self, product, qty, warehouse, origin, label, lot=None, extra=None, analytic=None, category=None,
                destination=None):
        """Use up stock from the farm warehouse.

        With an `analytic` account (the crop cycle / batch) and a cost `category` the move is that cost: Odoo values
        it (lot cost, average cost) and that value is charged to the analytic account."""
        if not warehouse:
            raise UserError(self.env._("The farm has no warehouse configured."))
        self._check_enough_stock(product, qty, warehouse, lot)
        extra = dict(extra or {})
        destination = destination or self.consumption_location(warehouse.company_id)
        if analytic:
            extra.update(agri_analytic_account_id=analytic.id, agri_category=category,
                         agri_charge_analytic=bool(category))
        moves = self.env['stock.move']
        for source, part in self._consume_sources(product, qty, warehouse, lot):
            moves |= self._stock_move(product, part, source, destination,
                                      origin, label, lot=lot, company=warehouse.company_id, extra=extra)
        return moves

    @api.model
    def _check_enough_stock(self, product, qty, warehouse, lot=None):
        """Stop before more is used up than the farm warehouse, sub-locations included, really has."""
        if not product.is_storable:
            return
        location = warehouse.lot_stock_id
        domain = [('product_id', '=', product.id), ('location_id', 'child_of', location.id)]
        if lot:
            domain.append(('lot_id', '=', lot.id))
        # sudo: farm users have no inventory rights
        on_hand = sum(self.env['stock.quant'].sudo().search(domain).mapped('quantity'))
        if product.uom_id.compare(qty, on_hand) > 0:
            raise UserError(self.env._(
                "Not enough stock of %(product)s in %(location)s: %(on_hand)s %(unit)s in stock, %(needed)s %(unit)s needed.",
                product=f"{product.display_name} ({lot.name})" if lot else product.display_name,
                location=location.display_name, on_hand=formatLang(self.env, on_hand, dp='Product Unit'),
                needed=formatLang(self.env, qty, dp='Product Unit'), unit=product.uom_id.name))

    @api.model
    def unconsume(self, moves, label):
        """Give back what these consumption moves took: the stock returns at the value it left with, the cost is
        taken off the crop cycle / batch (the analytic lines of the original moves are removed)."""
        returned = self.env['stock.move']
        done = moves.filtered(lambda m: m.state == 'done')
        already = self.env['stock.move'].sudo().search([('origin_returned_move_id', 'in', done.ids)]).origin_returned_move_id
        for move in done - already:
            lot_lines = move.move_line_ids.filtered('lot_id')
            lots = {line.lot_id: line.quantity for line in lot_lines}
            extra = {
                'origin_returned_move_id': move.id,
                'agri_analytic_account_id': move.agri_analytic_account_id.id,
                'agri_category': move.agri_category,
                'agri_activity_id': move.agri_activity_id.id,
            }
            if lots:
                for lot, qty in lots.items():
                    returned |= self._stock_move(move.product_id, qty, move.location_dest_id, move.location_id,
                                                 move.origin, label, lot=lot, company=move.company_id, extra=extra)
            else:
                returned |= self._stock_move(move.product_id, move.quantity, move.location_dest_id, move.location_id,
                                             move.origin, label, company=move.company_id, extra=extra)
            move.analytic_account_line_ids.sudo().unlink()
        return returned

    @api.model
    def _consume_sources(self, product, qty, warehouse, lot=None):
        """Where a quantity is taken from: [(location, quantity)].
        A lot may sit in a sub-location of the warehouse (a silo, a shelf). It is taken from where it really is,
        so that location is emptied, instead of leaving it full and driving the main stock location negative.
        Whatever is not found in a sub-location is taken from the warehouse stock location itself."""
        main = warehouse.lot_stock_id
        if not lot or not product.is_storable:
            return [(main, qty)]
        quants = self.env['stock.quant'].sudo().search([
            ('product_id', '=', product.id), ('lot_id', '=', lot.id), ('quantity', '>', 0),
            ('location_id', 'child_of', main.id)])
        sources, left = [], qty
        for quant in quants.sorted(lambda q: (q.location_id == main, -q.quantity)):
            if left <= 0:
                break
            part = min(left, quant.quantity)
            sources.append((quant.location_id, part))
            left -= part
        if left > 0:
            sources.append((main, left))
        return sources

    @api.model
    def receive(self, product, qty, warehouse, origin, label, lot=None, extra=None, source=None):
        """Receive produced goods into the farm warehouse."""
        if not warehouse:
            raise UserError(self.env._("The farm has no warehouse configured."))
        return self._stock_move(product, qty, source or self.production_location(warehouse.company_id), warehouse.lot_stock_id,
                                origin, label, lot=lot, company=warehouse.company_id, extra=extra)

    @api.model
    def post_line(self, account, name, amount, date, company, category=None, extra=None):
        """Post a signed analytic line: negative = cost, positive = revenue."""
        if not account:
            raise UserError(self.env._("No analytic account to post to. Confirm or start the record first."))
        return self.env['account.analytic.line'].sudo().create({
            'name': name, **self.env['account.analytic.line']._agri_account_vals(account), 'amount': amount,
            'date': date or fields.Date.context_today(self), 'company_id': company.id,
            'agri_category': category, **(extra or {}),
        })


class AgricultureAnalyticMixin(models.AbstractModel):
    """Cost / revenue / profit read from a record's analytic account.
    The model using it must define company_id and currency_id."""
    _name = 'agriculture.analytic.mixin'
    _description = 'Agriculture Analytic Totals'

    analytic_account_id = fields.Many2one('account.analytic.account',
                                          copy=False, readonly=True)
    # The models using this mixin redefine currency_id (usually related to the company currency).
    currency_id = fields.Many2one('res.currency')
    total_cost = fields.Monetary(compute='_compute_analytic_totals', string='Actual Cost',
                                 currency_field='currency_id')
    revenue = fields.Monetary(compute='_compute_analytic_totals', currency_field='currency_id')
    profit = fields.Monetary(compute='_compute_analytic_totals', currency_field='currency_id')

    @api.depends('analytic_account_id')
    @api.depends_context('company')
    def _compute_analytic_totals(self):
        totals = self.env['account.analytic.line']._agri_totals(self.analytic_account_id)
        for record in self:
            record.total_cost, record.revenue = totals.get(record.analytic_account_id, (0.0, 0.0))
            record.profit = record.revenue - record.total_cost

    def _create_analytic_account(self, label=None):
        """Create the record's analytic account once, under the Agriculture plan."""
        self.ensure_one()
        if self.analytic_account_id:
            return self.analytic_account_id
        account = self.env['account.analytic.account'].sudo().with_company(self.company_id).create({
            'name': label or self.display_name,
            'plan_id': self.env.ref('agriculture_basic.analytic_plan_agriculture').id,
            'company_id': self.company_id.id,
        })
        self.analytic_account_id = account
        return account

    def action_view_costs(self):
        self.ensure_one()
        return self.env['account.analytic.line']._agri_lines_action(self.analytic_account_id, 'Cost Lines')

    def action_view_revenue(self):
        self.ensure_one()
        return self.env['account.analytic.line']._agri_lines_action(self.analytic_account_id, 'Revenue Lines', True)
