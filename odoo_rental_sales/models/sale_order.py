# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AFFERO v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    """Created the class for inheriting the model sale order"""
    _inherit = 'sale.order'

    rental_status = fields.Selection(
        [('new', 'New'), ('confirmed', 'Confirmed'),
         ('expired', 'Expired'),
         ('cancel', 'Cancelled')],
        default='new', help='To show the rental status', string='Rental Status')


    def action_confirm(self):
        """Create rental contracts on confirm and update the rental statuses."""
        res = super(SaleOrder, self).action_confirm()
        for order in self:
            rental_lines = order.order_line.filtered('rental')
            if not rental_lines:
                continue
            for line in rental_lines:
                line.is_rental = True
                line.rental_status = 'confirmed'
                # don't create a second contract if this order is confirmed again
                if line.rental_contract_ids:
                    continue
                date_start = fields.Datetime.now()
                date_end = date_start + relativedelta(months=1)
                self.env['rental.order.contract'].create({
                    'partner_id': order.partner_id.id,
                    'product_id': line.product_id.id,
                    'qty': line.product_uom_qty,
                    'unit_price': line.price_unit,
                    'rental_order_id': line.id,
                    'sale_order_id': order.id,
                    'date_start': date_start,
                    'date_end': date_end,
                })
            order.rental_status = 'confirmed'
        return res


class SaleOrderLine(models.Model):
    """Created the class for inheriting the model sale order line"""
    _inherit = 'sale.order.line'
    _rec_name = 'reference_no'

    reference_no = fields.Char(string='Reference', readonly=True,
                               default=lambda self: _('New'),
                               help='To create reference number for sale order line')
    initial_contract_id = fields.Many2one(
        'rental.order.contract', string='Initial Contract',
        compute='_compute_contracts', help='To add initial contract')
    current_contract_id = fields.Many2one(
        'rental.order.contract', string='Current Contract',
        compute='_compute_contracts', help='To add the current contract')
    last_renewal_time = fields.Datetime(
        string='Last Renewal Time', compute='_compute_contracts',
        help='To store the last renewal time of the contract')

    initial_start = fields.Datetime(string='Start Date', related='initial_contract_id.date_start',
                                    help='To add the initial contract start date')
    initial_end = fields.Datetime(string='End Date', related='initial_contract_id.date_end',
                                  help='To add initial contract end date')
    initial_qty = fields.Float(string='Quantity', related='initial_contract_id.qty',
                               help='To add initial contract product quantity')
    partner_id = fields.Many2one('res.partner', string='Partner',
                                 help='To store the partner of the corresponding sale order')
    current_start = fields.Datetime(string='Start Date', related='current_contract_id.date_start',
                                    help='To add the current contract start date')
    current_end = fields.Datetime(string='End Date', related='current_contract_id.date_end',
                                  help='To add the current contract end date')
    current_qty = fields.Float(string='Quantity', related='current_contract_id.qty',
                               help='To add the current contract product quantity')
    is_rental = fields.Boolean(string='Rental',
                               help='To check the sale order line contains rental product or not')
    rental = fields.Boolean(string='Rental', related='product_id.rental',
                            help='To check the sale order line product is rental product')
    rental_status = fields.Selection(
        [('new', 'New'), ('confirmed', 'Confirmed'),
         ('cancel', 'Cancelled')],
        default='new', help='To show the rental status', string='Rental Status')
    rental_contract_ids = fields.One2many('rental.order.contract',
                                          'rental_order_id',
                                          string='Rental Contract',
                                          help='To Shows the rental contract')

    @api.depends('rental_contract_ids',
                 'rental_contract_ids.date_start',
                 'rental_contract_ids.date_end',
                 'rental_contract_ids.contract_status')
    def _compute_contracts(self):
        """Initial = contract with the earliest start date (creation date if
        it has none). Current = active contract covering now (latest start if
        several). Last renewal = its end date."""
        now = fields.Datetime.now()
        for rec in self:
            contracts = rec.rental_contract_ids.filtered(
                lambda c: c.contract_status != 'cancel')
            rec.initial_contract_id = contracts.sorted(
                key=lambda c: (c.date_start or c.create_date or now, c.id))[:1]
            active = contracts.filtered(
                lambda c: c.date_start and c.date_end
                          and c.date_start <= now <= c.date_end)
            current = active.sorted('date_start', reverse=True)[:1]
            rec.current_contract_id = current
            rec.last_renewal_time = current.date_end if current else False

    @api.onchange('initial_start', 'initial_end', 'current_start', 'current_end')
    def _onchange_initial_start(self):
        """Checking the end date is less than start date"""
        if self.initial_start and self.initial_end and self.initial_start > self.initial_end:
            raise UserError(
                _('The end date must be after or the same as the start date'))
        if self.current_start and self.current_end and self.current_start > self.current_end:
            raise UserError(
                _('The end date must be after or the same as the start date'))

    @api.model_create_multi
    def create(self, vals_list):
        """ Function for adding reference number to the sale order line """
        for vals in vals_list:
            if vals.get('reference_no', _('New')) == _('New'):
                vals['reference_no'] = self.env['ir.sequence'].next_by_code(
                    'sale.order.line') or _('New')
        return super(SaleOrderLine, self).create(vals_list)

    def action_confirm(self):
        """ Button function that confirm the order line products """
        self.rental_status = 'confirmed'

    def action_cancel(self):
        """ Button function that cancel the order """
        self.rental_status = 'cancel'

    def action_renew_contract(self):
        """Renew the rental order: ONE new contract that continues from the
        latest contract, with the same duration."""
        self.ensure_one()
        now = fields.Datetime.now()

        # latest non-cancelled contract (by end date), else the newest one
        last = self.rental_contract_ids.filtered(
            lambda c: c.contract_status != 'cancel' and c.date_end
        ).sorted('date_end', reverse=True)[:1]
        if not last:
            last = self.rental_contract_ids.sorted('id', reverse=True)[:1]

        # new period starts when the last one ends (or now if already expired)
        date_start = max(last.date_end, now) if last and last.date_end else now
        if last and last.date_start and last.date_end \
                and last.date_end > last.date_start:
            date_end = date_start + (last.date_end - last.date_start)
        else:
            date_end = date_start + relativedelta(months=1)

        contract_rec = self.env['rental.order.contract'].create({
            'partner_id': last.partner_id.id if last else self.order_id.partner_id.id,
            'product_id': last.product_id.id if last else self.product_id.id,
            'rental_order_id': self.id,
            'sale_order_id': last.sale_order_id.id if last else self.order_id.id,
            'qty': last.qty if last else self.product_uom_qty,
            'unit_price': last.unit_price if last else self.price_unit,
            'date_start': date_start,
            'date_end': date_end,
        })
        return {
            'name': _('Renew Rental Order'),
            'view_mode': 'form',
            'res_model': 'rental.order.contract',
            'type': 'ir.actions.act_window',
            'target': 'new',
            'res_id': contract_rec.id,
        }
