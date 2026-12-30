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
from odoo.tools import float_compare

from .dispatch_tools import is_internal_write


class PharmaShipmentLine(models.Model):
    """One packed batch of a delivery on a shipment.

    Lines are created and removed with the delivery's packed move lines: the
    batch, package, unit and quantity all come from the move line and are
    never entered again. The value and taxes come from the sales order line
    (or the product) for the delivery challan; the received and damaged
    quantities are the customer's count at proof of delivery.
    """
    _name = 'pharma.shipment.line'
    _description = 'Pharma Shipment Line'
    _order = 'shipment_id, delivery_id, package_id, product_id, id'

    shipment_id = fields.Many2one(
        comodel_name='pharma.shipment', required=True, index=True, ondelete='cascade')
    delivery_id = fields.Many2one(
        comodel_name='pharma.shipment.delivery', required=True,
        index=True, ondelete='cascade')
    move_line_id = fields.Many2one(
        comodel_name='stock.move.line', string='Delivery Line', required=True,
        index=True, ondelete='restrict',
        help='Packed line of the delivery order, with its batch.')
    picking_id = fields.Many2one(
        related='move_line_id.picking_id', string='Delivery Order', store=True, index=True)
    move_id = fields.Many2one(related='move_line_id.move_id', string='Stock Move')
    product_id = fields.Many2one(related='move_line_id.product_id', store=True, index=True)
    lot_id = fields.Many2one(related='move_line_id.lot_id', string='Batch', store=True, index=True)
    lot_status = fields.Selection(related='lot_id.lot_status', string='QA Status')
    manufacture_date = fields.Date(related='lot_id.manufacture_date', string='Mfg. Date')
    expiration_date = fields.Date(
        string='Expiry Date', compute='_compute_expiration_date', store=True)
    uom_id = fields.Many2one(related='move_line_id.product_uom_id', string='Unit', store=True)
    package_id = fields.Many2one(
        related='move_line_id.result_package_id', string='Package', store=True, index=True)
    package_type_id = fields.Many2one(related='package_id.package_type_id', string='Package Type')
    hsn_code = fields.Char(compute='_compute_hsn_code', string='HSN Code')
    quantity = fields.Float(
        related='move_line_id.quantity', string='Shipped', store=True,
        help='Packed quantity of the delivery line.')
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    state = fields.Selection(related='shipment_id.state', store=True)

    # ---- Temperature: each product is judged against its own range ------
    product_temp_min = fields.Float(
        compute='_compute_product_range', string='Product Min (°C)', digits=(4, 1))
    product_temp_max = fields.Float(
        compute='_compute_product_range', string='Product Max (°C)', digits=(4, 1))
    excursion_hold = fields.Boolean(
        string='On Hold (Excursion)', compute='_compute_excursion_hold', store=True,
        help='A logger reading of this delivery fell outside the product\'s own '
             'storage range. Products whose range still covers the reading are not held.')

    # ---- Value for the delivery challan ---------------------------------
    currency_id = fields.Many2one(related='company_id.currency_id')
    price_unit = fields.Float(
        string='Unit Value', digits='Product Price',
        compute='_compute_price_tax', store=True, readonly=False, precompute=True,
        help='Price of the sales order line net of discount, or the sales price '
             'of the product. Printed on the delivery challan.')
    tax_ids = fields.Many2many(
        comodel_name='account.tax', relation='pharma_shipment_line_tax_rel',
        column1='line_id', column2='tax_id', string='Taxes',
        compute='_compute_price_tax', store=True, readonly=False, precompute=True,
        help='Taxes of the sales order line, or the customer taxes of the product.')
    value = fields.Monetary(compute='_compute_amounts', string='Taxable Value')
    tax_amount = fields.Monetary(compute='_compute_amounts', string='Tax')
    total_amount = fields.Monetary(compute='_compute_amounts', string='Total')

    # ---- Proof of delivery ------------------------------------------------
    received_qty = fields.Float(
        string='Received', digits='Product Unit',
        compute='_compute_received_qty', store=True,
        help='Quantity accepted by the customer in good condition: '
             'the shipped quantity less the damaged quantity.')
    damaged_qty = fields.Float(string='Damaged', digits='Product Unit',
                               help='Quantity delivered damaged.')
    shortage_qty = fields.Float(
        string='Short', digits='Product Unit', compute='_compute_shortage_qty', store=True,
        help='Shipped quantity that did not arrive.')
    receipt_note = fields.Char(string='Receipt Remarks')

    _shipment_move_line_uniq = models.Constraint(
        'unique(shipment_id, move_line_id)',
        'A delivery line can appear only once on a shipment.',
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------
    @api.depends('move_line_id.lot_id.expiration_date', 'move_line_id.expiration_date')
    def _compute_expiration_date(self):
        for line in self:
            lot = line.move_line_id.lot_id
            expiry = ('expiry_date' in lot._fields and lot.expiry_date) \
                or lot.expiration_date or line.move_line_id.expiration_date
            line.expiration_date = fields.Date.to_date(expiry) if expiry else False

    @api.depends('product_id')
    def _compute_hsn_code(self):
        for line in self:
            product = line.product_id
            line.hsn_code = (
                product.product_tmpl_id.hsn_code
                or ('l10n_in_hsn_code' in product._fields and product.l10n_in_hsn_code)
                or ('hs_code' in product._fields and product.hs_code)
                or False)

    @api.depends('product_id', 'lot_id')
    def _compute_display_name(self):
        for line in self:
            name = line.product_id.display_name or ''
            line.display_name = '%s (%s)' % (name, line.lot_id.name) if line.lot_id else name

    @api.depends('product_id.is_storage', 'product_id.min_temperature',
                 'product_id.max_temperature', 'product_id.storage_category_id')
    def _compute_product_range(self):
        for line in self:
            limits = line.product_id.product_tmpl_id._pharma_temperature_range() \
                if line.product_id else None
            line.product_temp_min, line.product_temp_max = limits or (0.0, 0.0)

    @api.depends('delivery_id.temperature_ids.temperature',
                 'delivery_id.temperature_ids.is_excursion',
                 'product_id.is_storage', 'product_id.min_temperature',
                 'product_id.max_temperature', 'product_id.storage_category_id')
    def _compute_excursion_hold(self):
        for line in self:
            line.excursion_hold = bool(line._pharma_out_of_range(
                line.delivery_id.temperature_ids.filtered('is_excursion')))

    def _pharma_out_of_range(self, readings):
        """Readings outside the product's own range (its class range when the
        product has none)."""
        self.ensure_one()
        limits = self.product_id.product_tmpl_id._pharma_temperature_range() \
            if self.product_id else None
        if not limits:
            return readings.browse()
        low, high = limits
        return readings.filtered(lambda r: r.temperature < low or r.temperature > high)

    def _sale_line(self):
        self.ensure_one()
        move = self.move_line_id.move_id
        return 'sale_line_id' in move._fields and move.sale_line_id

    @api.depends('move_line_id')
    def _compute_price_tax(self):
        """Value of the line before tax, in the move-line unit: the sales order
        price net of discount when Sales is installed, otherwise the product's
        sales price."""
        for line in self:
            move_line = line.move_line_id
            if not move_line:
                line.price_unit = 0.0
                line.tax_ids = False
                continue
            sale_line = line._sale_line()
            if sale_line:
                price = sale_line.price_unit * (1 - (sale_line.discount or 0.0) / 100.0)
                line.price_unit = sale_line.product_uom_id._compute_price(price, move_line.product_uom_id)
                line.tax_ids = sale_line.tax_ids
            else:
                product = move_line.product_id
                line.price_unit = product.uom_id._compute_price(product.lst_price, move_line.product_uom_id)
                company = move_line.picking_id.company_id or self.env.company
                line.tax_ids = product.taxes_id.filtered(
                    lambda t: t.company_id in company.parent_ids)

    def _tax_result(self):
        self.ensure_one()
        return self.tax_ids.compute_all(
            self.price_unit, currency=self.currency_id, quantity=self.quantity,
            product=self.product_id, partner=self.shipment_id.partner_id)

    @api.depends('quantity', 'price_unit', 'tax_ids')
    def _compute_amounts(self):
        for line in self:
            if not line.tax_ids:
                amount = line.quantity * line.price_unit
                line.value = line.total_amount = (
                    line.currency_id.round(amount) if line.currency_id else amount)
                line.tax_amount = 0.0
                continue
            res = line._tax_result()
            line.value = res['total_excluded']
            line.total_amount = res['total_included']
            line.tax_amount = res['total_included'] - res['total_excluded']

    @api.depends('quantity', 'damaged_qty')
    def _compute_received_qty(self):
        for line in self:
            line.received_qty = max(line.quantity - line.damaged_qty, 0.0)

    @api.depends('quantity', 'received_qty', 'damaged_qty')
    def _compute_shortage_qty(self):
        for line in self:
            line.shortage_qty = max(line.quantity - line.received_qty - line.damaged_qty, 0.0)

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------
    @api.constrains('move_line_id', 'delivery_id')
    def _check_delivery_line(self):
        """A line belongs to the delivery order of its delivery."""
        for line in self:
            if line.move_line_id.picking_id != line.delivery_id.picking_id \
                    or line.shipment_id != line.delivery_id.shipment_id:
                raise ValidationError(self.env._(
                    'Line %(product)s does not belong to delivery %(picking)s.',
                    product=line.product_id.display_name,
                    picking=line.delivery_id.picking_id.name))

    @api.constrains('quantity', 'received_qty', 'damaged_qty')
    def _check_received_qty(self):
        for line in self:
            if line.received_qty < 0 or line.damaged_qty < 0:
                raise ValidationError(self.env._(
                    'Received and damaged quantities cannot be negative.'))
            if float_compare(line.damaged_qty, line.quantity,
                             precision_digits=self.env['decimal.precision'].precision_get('Product Unit')) > 0:
                raise ValidationError(self.env._(
                    'The damaged quantity of %s is more than was shipped.',
                    line.product_id.display_name))

    # ------------------------------------------------------------------
    # Lines follow the delivery order; the customer's count is entered
    # only while the goods are on the road.
    # ------------------------------------------------------------------
    # The received quantity follows from the damaged one: only the damage is entered.
    POD_FIELDS = {'damaged_qty', 'receipt_note'}

    def _check_internal(self):
        if not (self.env.su or is_internal_write()):
            raise UserError(self.env._(
                'Shipment lines follow the packed lines of their delivery order: '
                'change the delivery order, or add or remove the delivery on the shipment.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_internal()
        return super().create(vals_list)

    def write(self, vals):
        """The proof-of-delivery count is entered while the goods travel; the
        rest of a line comes from its delivery order."""
        if 'received_qty' in vals and not (self.env.su or is_internal_write()):
            raise UserError(self.env._(
                'The received quantity is the shipped quantity less the damaged '
                'quantity: enter the damaged quantity.'))
        if vals.keys() <= self.POD_FIELDS:
            closed = self.shipment_id.filtered(
                lambda s: s.state not in ('dispatched', 'in_transit', 'on_hold'))
            if closed:
                raise UserError(self.env._(
                    'The received quantities of %s are entered while the goods are on '
                    'the road, before the shipment is closed.',
                    ', '.join(closed.mapped('name'))))
            return super().write(vals)
        self._check_internal()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_internal_only(self):
        self._check_internal()
