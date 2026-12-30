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
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class PharmaShipmentTemperature(models.Model):
    """A logger reading of one cold-chain delivery during the journey.

    The reading is an alert when it leaves the range of the delivery's
    temperature class. Each product of the delivery is then judged against
    its own range: only products outside it are put on hold. Readings can be
    typed in, or imported from the logger's CSV export with the standard
    Import feature of the list.
    """
    _name = 'pharma.shipment.temperature'
    _description = 'Shipment Temperature Reading'
    _order = 'reading_time, id'

    shipment_id = fields.Many2one('pharma.shipment',                                   required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    logger_id = fields.Many2one(
        'maintenance.equipment', index=True,
        domain="[('category_id.is_temperature_logger', '=', True)]",
        help='Logger that recorded the reading; it tells which delivery it belongs to.')
    delivery_id = fields.Many2one(
        'pharma.shipment.delivery', index=True,
        compute='_compute_delivery_id', store=True, readonly=False,
        domain="[('shipment_id', '=', shipment_id), ('is_cold_chain', '=', True)]",
        help='Cold-chain delivery the reading belongs to: the one carrying the '
             'logger, or the only cold-chain delivery of the shipment.')
    reading_time = fields.Datetime(string='Time', required=True,
                                   default=fields.Datetime.now)
    temperature = fields.Float(string='Temperature (°C)', required=True,
                               digits=(4, 1))
    source = fields.Selection([
        ('manual', 'Manual'),
        ('logger', 'Data Logger'),
    ], required=True, default='manual')
    location = fields.Char()
    is_excursion = fields.Boolean(
        string='Alert', compute='_compute_is_excursion', store=True,
        help='Reading outside the range of the delivery\'s temperature class.')
    is_hold = fields.Boolean(
        string='Puts Products on Hold', compute='_compute_is_hold', store=True,
        help='At least one product of the delivery must be kept within a range '
             'this reading is outside of.')
    held_products = fields.Char(compute='_compute_is_hold', store=True, string='Products on Hold')

    @api.depends('logger_id', 'shipment_id.delivery_ids.logger_ids',
                 'shipment_id.delivery_ids.is_cold_chain')
    def _compute_delivery_id(self):
        for reading in self:
            deliveries = reading.shipment_id.delivery_ids
            if reading.logger_id:
                carrying = deliveries.filtered(lambda d: reading.logger_id in d.logger_ids)
                if carrying:
                    reading.delivery_id = carrying[0]
                    continue
            if reading.delivery_id in deliveries:
                continue
            cold = deliveries.filtered('is_cold_chain')
            reading.delivery_id = cold if len(cold) == 1 else False

    @api.depends('temperature', 'delivery_id.storage_class_id',
                 'delivery_id.temp_min', 'delivery_id.temp_max', 'delivery_id.is_cold_chain')
    def _compute_is_excursion(self):
        for reading in self:
            delivery = reading.delivery_id
            reading.is_excursion = bool(
                delivery.is_cold_chain
                and (reading.temperature < delivery.temp_min
                     or reading.temperature > delivery.temp_max))

    @api.depends('is_excursion', 'temperature', 'delivery_id.line_ids.product_id',
                 'delivery_id.line_ids.product_id.is_storage',
                 'delivery_id.line_ids.product_id.min_temperature',
                 'delivery_id.line_ids.product_id.max_temperature',
                 'delivery_id.line_ids.product_id.storage_category_id')
    def _compute_is_hold(self):
        for reading in self:
            held = reading.delivery_id.line_ids.filtered(
                lambda line: reading.is_excursion and line._pharma_out_of_range(reading))
            reading.is_hold = bool(held)
            reading.held_products = ', '.join(held.product_id.mapped('display_name')) or False

    @api.constrains('delivery_id', 'logger_id')
    def _check_delivery(self):
        for reading in self:
            if reading.delivery_id and reading.delivery_id.shipment_id != reading.shipment_id:
                raise ValidationError(self.env._(
                    'The reading of %s belongs to one of its own deliveries.',
                    reading.shipment_id.name))
            if reading.shipment_id.temperature_controlled and not reading.delivery_id:
                raise ValidationError(self.env._(
                    'Shipment %s carries several cold-chain deliveries: choose the logger '
                    'or the delivery of the reading.', reading.shipment_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        """Readings belong to an open journey; a reading that puts products on
        hold on the road stops the shipment for QA."""
        readings = super().create(vals_list)
        readings._check_shipment_open()
        readings.shipment_id._hold_for_excursion()
        return readings

    def write(self, vals):
        """Once the vehicle has left, the log is the GMP record of the journey:
        only QA corrects a reading, and the correction is logged."""
        self._check_shipment_open()
        left = self.filtered(lambda r: r.shipment_id.dispatch_date)
        if left and not self.env.su:
            if not self.env.user.has_group('pharmaceutical_base.group_pharma_role_qa'):
                raise AccessError(self.env._(
                    'Temperature readings of a dispatched shipment are corrected by QA only.'))
            for reading in left:
                reading.shipment_id.message_post(body=self.env._(
                    'Temperature reading of %(time)s corrected by %(user)s: %(old)s °C.',
                    time=fields.Datetime.to_string(reading.reading_time),
                    user=self.env.user.name, old=reading.temperature))
        res = super().write(vals)
        self._check_shipment_open()
        self.shipment_id._hold_for_excursion()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_open(self):
        """Readings are the GMP record of the journey once the vehicle has left."""
        left = self.shipment_id.filtered(lambda s: s.dispatch_date)
        if left:
            raise UserError(self.env._(
                'Temperature readings of dispatched shipment %s cannot be deleted.',
                ', '.join(left.mapped('name'))))

    def _check_shipment_open(self):
        closed = self.shipment_id.filtered(lambda s: s.state in ('delivered', 'returned', 'cancel'))
        if closed:
            raise UserError(self.env._(
                'The temperature log of %s is closed.', ', '.join(closed.mapped('name'))))
