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
from odoo.exceptions import UserError

from .dispatch_tools import internal_write, is_shipment_validation

# Shipment states of a journey still under way (pharma_shipment.ACTIVE_STATES).
SHIPMENT_ON_THE_ROAD = ('dispatched', 'in_transit', 'on_hold')


def _unreleased_lots_message(env, lots):
    labels = dict(env['stock.lot']._fields['lot_status']._description_selection(env))
    return '\n'.join(
        '- %s (%s): %s' % (lot.name, lot.product_id.display_name,
                           labels.get(lot.lot_status, lot.lot_status))
        for lot in lots)


class StockPicking(models.Model):
    """Delivery orders: one per temperature class, put on shipments once packed."""
    _inherit = 'stock.picking'

    delivery_confirmation_ids = fields.One2many(
        comodel_name='pharma.delivery.confirmation',
        inverse_name='picking_id',
        string='Delivery Confirmations',
        help='Delivery proof records linked to this transfer.',
    )
    delivery_confirmation_count = fields.Integer(
        string='Confirmation Count',
        compute='_compute_delivery_confirmation_count',
        help='Total number of delivery confirmations recorded for this transfer.',
    )

    @api.depends('delivery_confirmation_ids')
    def _compute_delivery_confirmation_count(self):
        """Count linked delivery confirmations."""
        for picking in self:
            picking.delivery_confirmation_count = len(picking.delivery_confirmation_ids)

    def action_view_delivery_confirmations(self):
        """Open proof of delivery confirmation(s) for this picking."""
        self.ensure_one()
        action = {
            'name': self.env._('Delivery Confirmations'),
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.delivery.confirmation',
            'view_mode': 'list,form',
            'domain': [('picking_id', '=', self.id)],
        }
        if len(self.delivery_confirmation_ids) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.delivery_confirmation_ids.id,
            })
        return action

    pharma_storage_class_id = fields.Many2one(
        comodel_name='stock.storage.category', string='Temperature Class',
        compute='_compute_pharma_storage_class', store=True, index=True,
        help='Temperature class of the products of this delivery. Customer '
             'deliveries are split per class.')
    pharma_mixed_classes = fields.Boolean(
        compute='_compute_pharma_storage_class', store=True,
        help='The delivery mixes products of several temperature classes.')
    pharma_range_display = fields.Char(
        related='pharma_storage_class_id.pharma_range_display', string='Temperature Range')
    pharma_cold_chain = fields.Boolean(
        related='pharma_storage_class_id.pharma_cold_chain', string='Cold Chain')
    pharma_auto_join_done = fields.Boolean(
        copy=False,
        help='Technical: the delivery already got its automatic shipment (when it was '
             'first packed), or was put on a shipment by hand. Later changes never '
             'create a shipment for it again.')
    pharma_selectable = fields.Boolean(
        string='Can Go on a Shipment', compute='_compute_pharma_selectable',
        search='_search_pharma_selectable',
        help='Packed and not on a shipment, or alone on its own automatic draft shipment.')
    pharma_is_packed = fields.Boolean(
        string='Packed', compute='_compute_pharma_is_packed', store=True, index=True,
        help='Ready or done, with every reserved line in a package.')
    shipment_delivery_ids = fields.One2many(
        comodel_name='pharma.shipment.delivery', inverse_name='picking_id',
        string='Shipment Deliveries')
    pharma_shipment_id = fields.Many2one(
        comodel_name='pharma.shipment', string='Shipment',
        compute='_compute_pharma_shipment', store=True, index=True,
        help='Shipment carrying this delivery (cancelled shipments excluded).')
    shipment_ids = fields.Many2many(
        comodel_name='pharma.shipment', compute='_compute_shipment_ids',
        string='Shipment Records')
    shipment_count = fields.Integer(compute='_compute_shipment_ids', string='Shipments')
    checklist_template_id = fields.Many2one(
        comodel_name='pharma.dispatch.checklist.template', string='Dispatch Checklist',
        tracking=True, copy=False,
        domain="[('company_id', 'in', (False, company_id))]",
        help='Pre-loading checklist the vehicle must pass before this delivery is '
             'dispatched. Copied to its shipment.')
    dispatch_status = fields.Selection(
        selection=[
            ('not_assigned', 'Not on a Shipment'),
            ('fully_assigned', 'On a Shipment'),
        ],
        compute='_compute_dispatch_status', store=True, index=True,
        help='Whether the delivery is on a shipment.')

    @api.depends('picking_type_code', 'move_ids.product_id.storage_category_id',
                 'move_ids.product_id.storage_category_id.pharma_temp_min',
                 'move_ids.product_id.storage_category_id.pharma_temp_max')
    def _compute_pharma_storage_class(self):
        # The range is in the dependencies: a class that gets (or loses) its
        # range changes the temperature class of the deliveries already made.
        for picking in self:
            classes = picking.move_ids.product_id.storage_category_id._pharma_temp_classes() \
                if picking.picking_type_code == 'outgoing' else self.env['stock.storage.category']
            picking.pharma_storage_class_id = classes if len(classes) == 1 else False
            picking.pharma_mixed_classes = len(classes) > 1

    @api.depends('state', 'picking_type_code', 'move_line_ids.quantity',
                 'move_line_ids.result_package_id')
    def _compute_pharma_is_packed(self):
        for picking in self:
            lines = picking.move_line_ids.filtered(lambda ml: ml.quantity > 0)
            picking.pharma_is_packed = (
                picking.picking_type_code == 'outgoing'
                and picking.state in ('assigned', 'done')
                and bool(lines) and all(ml.result_package_id for ml in lines))

    @api.depends('shipment_delivery_ids.shipment_id', 'shipment_delivery_ids.state')
    def _compute_pharma_shipment(self):
        for picking in self:
            picking.pharma_shipment_id = picking.sudo().shipment_delivery_ids.filtered(
                lambda d: d.state != 'cancel').shipment_id[:1]

    @api.depends('shipment_delivery_ids.shipment_id', 'shipment_delivery_ids.state')
    def _compute_shipment_ids(self):
        for picking in self:
            shipments = picking.shipment_delivery_ids.shipment_id
            picking.shipment_ids = shipments
            picking.shipment_count = len(shipments.filtered(lambda s: s.state != 'cancel'))

    @api.depends('picking_type_code', 'state', 'pharma_shipment_id')
    def _compute_dispatch_status(self):
        for picking in self:
            if picking.picking_type_code != 'outgoing' or picking.state == 'cancel':
                picking.dispatch_status = False
            else:
                picking.dispatch_status = 'fully_assigned' if picking.pharma_shipment_id \
                    else 'not_assigned'

    # ------------------------------------------------------------------
    # Only QA-released batches leave for a customer
    # ------------------------------------------------------------------
    def _pharma_is_customer_delivery(self):
        self.ensure_one()
        return self.picking_type_code == 'outgoing' and self.location_dest_id.usage == 'customer'

    def _pharma_unreleased_lots(self):
        """Batches on the delivery that QA has not released."""
        return self.move_line_ids.filtered('quantity').lot_id.filtered(
            lambda lot: lot.lot_status != 'released')

    def _pharma_check_released_lots(self):
        """Only QA-released batches may leave for a customer."""
        for picking in self.filtered(lambda p: p._pharma_is_customer_delivery()):
            lots = picking._pharma_unreleased_lots()
            if lots:
                raise UserError(self.env._(
                    'GMP: only QA-released batches can be delivered to a customer. '
                    '%(picking)s contains batches that are not released:\n%(lots)s',
                    picking=picking.name, lots=_unreleased_lots_message(self.env, lots)))

    def _pharma_transit_on_shipment(self):
        """Loggers, cold boxes and transit readings are the shipment's."""
        return is_shipment_validation() and bool(self.sudo().pharma_shipment_id)

    def _pharma_ships_by_shipment(self):
        return self._pharma_is_customer_delivery()

    def _pharma_on_the_road(self):
        return self.sudo().pharma_shipment_id.state in SHIPMENT_ON_THE_ROAD

    def _pharma_shipment_delivery(self):
        self.ensure_one()
        return self.sudo().pharma_shipment_id.delivery_ids.filtered(
            lambda d: d.picking_id == self)

    def _pharma_transit_loggers(self):
        return self._pharma_shipment_delivery().logger_ids

    def _pharma_record_transit_readings(self, readings):
        """Logger readings uploaded in Cold Chain become the shipment's
        temperature log; a reading outside a product's range holds it."""
        self.ensure_one()
        delivery = self._pharma_shipment_delivery()
        if not delivery or delivery.shipment_id.state not in SHIPMENT_ON_THE_ROAD:
            return False
        loggers = delivery.logger_ids
        return self.env['pharma.shipment.temperature'].sudo().create([{
            'shipment_id': delivery.shipment_id.id,
            'delivery_id': delivery.id,
            'logger_id': reading['logger_id'] if reading.get('logger_id') in loggers.ids
            else loggers[:1].id,
            'reading_time': reading['read_on'],
            'temperature': reading['value'],
            'source': 'logger',
        } for reading in readings])

    def button_validate(self):
        """Customer deliveries leave on a shipment: they are validated by the
        shipment's Dispatch, not by hand."""
        # Server-only flag: a context key sent over RPC must not skip this rule.
        if not is_shipment_validation():
            for picking in self.filtered(lambda p: p.state not in ('done', 'cancel')
                                         and p._pharma_is_customer_delivery()):
                shipment = picking.sudo().pharma_shipment_id
                if not shipment:
                    raise UserError(self.env._(
                        '%s goes to a customer: put it on a shipment (Create / Add to '
                        'Shipment). It is validated when the shipment is dispatched.',
                        picking.name))
                if shipment.dispatch_date:
                    continue  # left before this rule: may still be closed by hand
                raise UserError(self.env._(
                    '%(picking)s is on shipment %(shipment)s, which is not dispatched yet. '
                    'It is validated automatically when the shipment is dispatched.',
                    picking=picking.name, shipment=shipment.name))
        return super().button_validate()

    def _action_done(self):
        self._pharma_check_released_lots()
        res = super()._action_done()
        self._pharma_delivery_changed()
        return res

    def action_cancel(self):
        """A cancelled delivery leaves its draft shipment; an automatic shipment
        left empty is cancelled."""
        res = super().action_cancel()
        cancelled = self.filtered(lambda p: p.state == 'cancel')
        deliveries = cancelled.sudo().shipment_delivery_ids.filtered(lambda d: d.state == 'draft')
        if deliveries:
            shipments = deliveries.shipment_id
            with internal_write():
                deliveries.unlink()
                shipments.filtered(lambda s: s.auto_created and not s.delivery_ids).write(
                    {'state': 'cancel'})
        return res

    # ------------------------------------------------------------------
    # Shipments
    # ------------------------------------------------------------------
    def _pharma_delivery_changed(self):
        """Keep shipments in step with the deliveries: a draft shipment follows
        the packed lines of its deliveries, and a delivery packed for the first
        time joins its customer's draft shipment (or gets its own)."""
        for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing'):
            shipment = picking.sudo().pharma_shipment_id
            if shipment.state == 'draft':
                picking.sudo().shipment_delivery_ids.filtered(
                    lambda d: d.shipment_id == shipment)._sync_lines()
            elif not shipment and picking.pharma_is_packed and not picking.pharma_auto_join_done:
                picking._pharma_auto_create_shipment()

    def _pharma_alone_on_auto_shipment(self):
        """The draft shipment created automatically for this delivery alone, if
        it is still like that: the delivery can be moved to another shipment."""
        self.ensure_one()
        shipment = self.sudo().pharma_shipment_id
        if shipment and shipment.state == 'draft' and shipment.auto_created \
                and shipment.delivery_ids.picking_id == self.sudo():
            return shipment
        return shipment.browse()

    def _compute_pharma_selectable(self):
        for picking in self:
            picking.pharma_selectable = picking.pharma_is_packed and (
                not picking.sudo().pharma_shipment_id
                or bool(picking._pharma_alone_on_auto_shipment()))

    def _search_pharma_selectable(self, operator, value):
        """Packed deliveries without a shipment, or alone on their own
        automatic draft shipment."""
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        Delivery = self.env['pharma.shipment.delivery'].sudo()
        counts = Delivery._read_group(
            [('shipment_id.state', '=', 'draft'), ('shipment_id.auto_created', '=', True)],
            ['shipment_id'], ['__count'])
        single = [shipment.id for shipment, count in counts if count == 1]
        domain = ['&', ('pharma_is_packed', '=', True),
                  '|', ('pharma_shipment_id', '=', False), ('pharma_shipment_id', 'in', single)]
        return domain if (operator == '=') == value else ['!'] + domain

    def _pharma_shipment_vals(self):
        """What a new shipment takes from its first delivery."""
        self.ensure_one()
        expected = self.date_deadline
        if expected and self.scheduled_date and expected < self.scheduled_date:
            expected = False
        return {
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'scheduled_date': self.scheduled_date or fields.Datetime.now(),
            'expected_delivery_date': expected,
            'note': self.note,
        }

    def _pharma_open_shipment(self):
        """The draft shipment this delivery joins when it is first packed: one
        already serving the same customer address (same company), preferring
        one with a delivery of the same order, then one for the same day,
        then the oldest. Deliveries of one order are found through their
        stock references (Odoo's procurement group), not by their origin text."""
        self.ensure_one()
        shipments = self.env['pharma.shipment'].sudo().search([
            ('state', '=', 'draft'),
            ('partner_id', '=', self.partner_id.id),
            ('company_id', '=', self.company_id.id),
        ], order='id')
        if not shipments:
            return shipments
        references = self.sudo().reference_ids
        same_order = references and shipments.filtered(
            lambda s: s.delivery_ids.picking_id.reference_ids & references)
        if same_order:
            return same_order[0]
        day = self.scheduled_date and self.scheduled_date.date()
        same_day = day and shipments.filtered(
            lambda s: s.scheduled_date and s.scheduled_date.date() == day)
        return (same_day or shipments)[0]

    def _pharma_auto_create_shipment(self):
        """A delivery packed for the first time joins the draft shipment already
        serving its customer address, or gets its own draft shipment. Done
        once: a delivery taken off a shipment later stays free. Turned off by
        ``pharma_no_auto_shipment``."""
        if self.env.context.get('pharma_no_auto_shipment'):
            return self.env['pharma.shipment']
        shipments = self.env['pharma.shipment'].sudo()
        for picking in self.filtered(lambda p: p.pharma_is_packed and p.partner_id
                                     and not p.sudo().pharma_shipment_id
                                     and not p.pharma_auto_join_done
                                     and p._pharma_is_customer_delivery()):
            picking.sudo().pharma_auto_join_done = True
            shipment = picking._pharma_open_shipment()
            if shipment:
                with internal_write():
                    shipment._add_pickings(picking)
                shipment.message_post(body=self.env._(
                    'Delivery order %s added automatically when it was packed.',
                    picking._get_html_link()))
            else:
                with internal_write():
                    shipment = shipments.with_company(picking.company_id).create(
                        dict(picking._pharma_shipment_vals(), auto_created=True))
                shipment._add_pickings(picking)
                shipment.message_post(body=self.env._(
                    'Created automatically when delivery order %s was packed.',
                    picking._get_html_link()))
            shipments |= shipment
        return shipments

    def _pharma_check_can_ship(self, shipment=None):
        """Same customer address, packed, and not on another shipment (unless
        alone on its own automatic draft shipment, from which it can move)."""
        _ = self.env._
        partner = (shipment and shipment.partner_id) or self[:1].partner_id
        problems = []
        for picking in self:
            name = picking.name
            current = picking.sudo().pharma_shipment_id
            if not picking._pharma_is_customer_delivery():
                problems.append(self.env._('%s is not a customer delivery.', name))
            elif picking.partner_id != partner:
                problems.append(self.env._('%(picking)s goes to %(address)s, not %(own)s: a shipment '
                                  'serves one customer address.',
                                  picking=name, address=picking.partner_id.display_name or '-',
                                  own=partner.display_name or '-'))
            elif not picking.pharma_is_packed:
                problems.append(self.env._('%s is not packed: put every reserved line in a package.', name))
            elif current and current != (shipment and shipment.sudo()) \
                    and not picking._pharma_alone_on_auto_shipment():
                problems.append(self.env._('%(picking)s is already on shipment %(shipment)s.',
                                  picking=name, shipment=current.name))
        if problems:
            raise UserError('\n'.join(problems))
        # Batches not QA-released may still be loaded on a draft shipment: Mark
        # Ready and Dispatch refuse them, and the shipment lists them meanwhile.

    def action_create_shipment(self):
        """Create / Add to Shipment: the selected deliveries of one customer
        address go on one draft shipment. A selected delivery alone on its own
        automatic shipment keeps that shipment for the others."""
        if not self:
            return False
        self.env['pharma.shipment']._check_shipment_builder()
        self._pharma_check_can_ship()
        own = self.env['pharma.shipment']
        for picking in self:
            own = picking._pharma_alone_on_auto_shipment()
            if own:
                break
        if own:
            shipment = own.with_env(self.env)
            shipment.check_access('write')
        else:
            shipment = self.env['pharma.shipment'].create(self[0]._pharma_shipment_vals())
        shipment._add_pickings(self)
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pharma.shipment',
            'res_id': shipment.id,
            'view_mode': 'form',
        }

    def action_view_shipments(self):
        """Open the shipments carrying this delivery order."""
        self.ensure_one()
        shipments = self.shipment_ids
        action = self.env['ir.actions.act_window']._for_xml_id('pharma_dispatch.pharma_shipment_action')
        action['domain'] = [('id', 'in', shipments.ids)]
        action['context'] = {'create': False}
        if len(shipments) == 1:
            action.update(view_mode='form', views=[(False, 'form')], res_id=shipments.id)
        return action
