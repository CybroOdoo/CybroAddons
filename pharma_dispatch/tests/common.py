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
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.pharmaceutical_base.tests.common import PharmaTestCommon
from odoo.addons.pharma_dispatch.models.dispatch_tools import shipment_validation


class PharmaDispatchCommon(PharmaTestCommon):
    """Released stock in temperature classes, packed deliveries, transporters,
    loggers, qualified cold boxes and the helpers the dispatch tests use to
    build shipments the same way.

    Everything is created here, so the tests run the same with or without
    the module's demo data. Dispatch steps run as the pharma operator (the
    User role); QA decisions use ``qa_user``.
    """

    # 1x1 transparent PNG, used as signature and checklist photo
    SIGNATURE = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkY'
                 'AAAAAYAAjCB0C8AAAAASUVORK5CYII=')
    VEHICLE = 'KL-07-AB-1234'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The tests build their shipments themselves; the delivery flow tests
        # turn the automatic shipment of packed deliveries back on.
        cls.env = cls.env(context=dict(cls.env.context, pharma_no_auto_shipment=True))
        ref = cls.env.ref
        cls.operator.group_ids += ref('stock.group_tracking_lot') + ref('stock.group_production_lot')
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.customers = ref('stock.stock_location_customers')
        cls.template = ref('pharma_dispatch.checklist_template_standard')
        cls.ambient_class = ref('pharma_dispatch.storage_class_ambient')
        cls.cold_class = ref('pharma_dispatch.storage_class_cold')
        cls.frozen_class = ref('pharma_dispatch.storage_class_frozen')

        Partner = cls.env['res.partner']
        cls.customer = Partner.create({'name': 'Test Pharmacy', 'is_company': True})
        cls.other_customer = Partner.create({'name': 'Other Hospital'})
        cls.carrier = Partner.create({
            'name': 'Qualified Carrier', 'is_company': True, 'transport_role': 'transporter'})
        cls.contract = cls._make_contract(cls.carrier)
        # No contract: the dispatch check refuses it.
        cls.bad_carrier = Partner.create({
            'name': 'Unqualified Carrier', 'is_company': True, 'transport_role': 'transporter'})
        cls.driver = cls._qualify(Partner.create({'name': 'Driver One', 'parent_id': cls.carrier.id}))
        cls.driver_2 = cls._qualify(
            Partner.create({'name': 'Escort Two', 'parent_id': cls.carrier.id}), 'escort')
        # A driver takes one shipment at a time: a second one on the road needs him.
        cls.driver_3 = cls._qualify(
            Partner.create({'name': 'Driver Three', 'parent_id': cls.carrier.id}))
        cls.other_driver = cls._qualify(
            Partner.create({'name': 'Driver X', 'parent_id': cls.bad_carrier.id}))

        Product = cls.env['product.product']
        # Cold 2–8 °C, kept at 2–8 °C itself.
        cls.cold = Product.create({
            'name': 'Test Vaccine', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': cls.cold_class.id,
            'is_storage': True, 'min_temperature': 2.0, 'max_temperature': 8.0,
        })
        cls.cold_tmpl = cls.cold.product_tmpl_id
        # Also in Cold 2–8 °C, but stable up to 10 °C.
        cls.cool = Product.create({
            'name': 'Test Insulin', 'is_storable': True, 'tracking': 'lot',
            'storage_category_id': cls.cold_class.id,
            'is_storage': True, 'min_temperature': 2.0, 'max_temperature': 10.0,
        })
        cls.ambient = Product.create({
            'name': 'Test Tablets', 'is_storable': True, 'tracking': 'lot',
            'lst_price': 12.5, 'storage_category_id': cls.ambient_class.id,
        })
        cls.lot_a = cls._released_stock(cls.cold, 'VAC-A', 100)
        cls.lot_b = cls._released_stock(cls.cold, 'VAC-B', 100)
        cls.lot_c = cls._released_stock(cls.ambient, 'TAB-A', 500)
        cls.lot_d = cls._released_stock(cls.cool, 'INS-A', 100)

        Category = cls.env['maintenance.equipment.category']
        logger_cat = Category.create({'name': 'Test Loggers', 'is_temperature_logger': True})
        Equipment = cls.env['maintenance.equipment']
        cls.logger = Equipment.create({'name': 'Test Logger 1', 'category_id': logger_cat.id})
        cls.logger_2 = Equipment.create({'name': 'Test Logger 2', 'category_id': logger_cat.id})
        cls.logger_3 = Equipment.create({'name': 'Test Logger 3', 'category_id': logger_cat.id})
        cls.box_type = cls.env['stock.package.type'].create({
            'name': 'Test Cold Box', 'is_cold_box': True,
            'qualified_class_ids': [Command.set(cls.cold_class.ids)]})
        cls.carton_type = cls.env['stock.package.type'].create({'name': 'Test Carton'})
        cls.box = cls.env['stock.package'].create(
            {'name': 'CB-TEST', 'package_type_id': cls.box_type.id})

    @classmethod
    def _qualify(cls, person, role='driver', **vals):
        """Give ``person`` the crew role with valid licence,
        cold-chain training and background check."""
        values = dict({
            'transport_role': role,
            'cold_chain_trained': True,
            'background_check_date': '2026-01-01', 'background_check_valid_until': '2099-12-31',
        }, **vals)
        if role == 'driver':
            values.setdefault('driving_licence_number', 'NJ D1234 56789 01234')
            values.setdefault('driving_licence_valid_until', '2099-12-31')
        person.write(values)
        return person

    @classmethod
    def _make_contract(cls, transporter, **vals):
        """An active contract, written straight to Active for test setup."""
        values = dict({
            'transporter_id': transporter.id,
            'date_start': '2020-01-01', 'date_end': '2099-12-31',
            'service_ambient': True, 'service_cold_chain': True,
        }, **vals)
        values.setdefault('document_ids', [Command.create(
            {'name': 'contract.pdf', 'raw': b'%PDF-1.4'})])
        contract = cls.env['pharma.transport.contract'].sudo().create(values)
        contract.state = 'active'
        return contract

    @classmethod
    def _released_stock(cls, product, name, qty, status='released', in_date=None):
        """A batch (QA-released by default) with ``qty`` units in stock."""
        lot = cls.env['stock.lot'].create({
            'name': name, 'product_id': product.id, 'lot_status': status})
        cls.env['stock.quant']._update_available_quantity(
            product, cls.stock, qty, lot_id=lot, in_date=in_date)
        return lot

    def setUp(self):
        """Dispatch is run by a pharma User, not the superuser."""
        super().setUp()
        self.env = self.env(user=self.operator)

    # ------------------------------------------------------------------
    # Delivery orders
    # ------------------------------------------------------------------
    def _delivery(self, moves, partner=None, template=True, check_assigned=True,
                  pack=True, box_type=None, scheduled_date=None):
        """A confirmed, reserved delivery order; ``moves`` is [(product, qty)].

        It carries the standard pre-loading checklist unless ``template`` is
        False. With ``pack`` (default), a cold-chain delivery is packed in a
        new cold box (``box_type``, the qualified one by default) and any
        other delivery in a carton, so it is packed."""
        vals = {
            'picking_type_id': self.warehouse.out_type_id.id,
            'partner_id': (partner or self.customer).id,
            'location_id': self.stock.id,
            'location_dest_id': self.customers.id,
            'checklist_template_id': self.template.id if template else False,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': self.stock.id, 'location_dest_id': self.customers.id,
            }) for product, qty in moves],
        }
        if scheduled_date:
            vals['scheduled_date'] = scheduled_date
        picking = self.env['stock.picking'].create(vals)
        picking.action_confirm()
        picking.action_assign()
        if check_assigned:
            self.assertEqual(picking.state, 'assigned')
        if pack and picking.move_line_ids:
            self._pack(picking, box_type)
        return picking

    def _pack(self, picking, box_type=None):
        """Put every reserved line of the delivery in one new package."""
        if box_type is None:
            box_type = self.box_type if picking.pharma_cold_chain else self.carton_type
        package = self.env['stock.package'].create({'package_type_id': box_type.id})
        picking.move_line_ids.filtered('quantity').result_package_id = package
        return package

    def _validated_delivery(self, qty=40, template=True, product=None):
        """A delivery of ``qty`` units (ambient tablets by default), packed and
        validated outside a shipment (as deliveries done before this rule)."""
        picking = self._delivery([(product or self.ambient, qty)], template=template)
        picking.move_ids.picked = True
        with shipment_validation():
            picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertTrue(picking.pharma_is_packed)
        return picking

    # ------------------------------------------------------------------
    # Shipments
    # ------------------------------------------------------------------
    def _empty_shipment(self, partner=None, **vals):
        """A draft shipment for ``partner`` (the customer) with no deliveries."""
        return self.env['pharma.shipment'].create(
            dict(vals, partner_id=(partner or self.customer).id))

    def _shipment_from(self, pickings=None, **vals):
        """A draft shipment carrying ``pickings`` (a new ambient delivery by default)."""
        pickings = pickings or self._delivery([(self.ambient, 5)])
        return self._empty_shipment(pickings[0].partner_id, **vals)._add_pickings(pickings)

    def _created_shipment(self, pickings=None):
        """The shipment Create / Add to Shipment makes for ``pickings``
        (a packed ambient delivery by default)."""
        pickings = pickings or self._delivery([(self.ambient, 40)])
        return self.env['pharma.shipment'].browse(pickings.action_create_shipment()['res_id'])

    def _cold_shipment(self, product=None, qty=10):
        """A draft shipment of one cold-chain delivery packed in a qualified cold box."""
        return self._created_shipment(self._delivery([(product or self.cold, qty)]))

    def _dispatch_vals(self, shipment):
        """Everything the dispatch checks ask for, except the checklist and loggers."""
        return {
            'transporter_id': self.carrier.id,
            'driver_ids': [Command.set(self.driver.ids)],
            'vehicle_number': self.VEHICLE,
            'expected_delivery_date': fields.Datetime.now() + timedelta(days=2),
            'transport_doc_type': 'lr',
            'transport_doc_number': 'TLR-%s' % shipment.id,
            'transport_doc_date': fields.Date.today(),
            'vehicle_seal_no': 'SEAL-%s' % shipment.id,
        }

    def _assign_loggers(self, shipment, loggers=None):
        """One logger per cold-chain delivery."""
        loggers = list(loggers or (self.logger, self.logger_2, self.logger_3))
        for delivery in shipment.delivery_ids.filtered('is_cold_chain'):
            if not delivery.logger_ids:
                delivery.logger_ids = loggers.pop(0)

    def _loaded(self, shipment, loggers=True, ready_error=None, **vals):
        """Fill the transport data (and loggers) and mark the shipment ready.

        With ``ready_error``, Mark Ready must refuse with that message; the
        shipment is then put in Ready anyway, as if the problem appeared after
        loading, to prove dispatch still stops it."""
        shipment.write(dict(self._dispatch_vals(shipment), **vals))
        if loggers:
            self._assign_loggers(shipment)
        if ready_error:
            with self.assertRaisesRegex(UserError, ready_error):
                shipment.action_ready()
            shipment.sudo().state = 'ready'
        else:
            shipment.action_ready()
        return shipment

    def _ready_to_dispatch(self, shipment, ready_error=None, **vals):
        """Ready, with its transport data and, for cold chain, a passed checklist."""
        self._loaded(shipment, ready_error=ready_error, **vals)
        if shipment.temperature_controlled:
            self._pass_checklist(shipment)
        return shipment

    def _dispatched(self, shipment=None, **vals):
        """A dispatched shipment (from a validated ambient delivery by default)."""
        shipment = shipment or self._created_shipment()
        self._ready_to_dispatch(shipment, **vals)
        shipment.action_dispatch()
        self.assertEqual(shipment.state, 'dispatched')
        return shipment

    def _split(self, shipment, pickings):
        """Run the split wizard moving the deliveries of ``pickings``."""
        action = shipment.action_open_split()
        wizard = self.env['pharma.shipment.split'].browse(action['res_id'])
        for wizard_line in wizard.line_ids:
            wizard_line.move = wizard_line.picking_id in pickings
        result = wizard.action_split()
        return self.env['pharma.shipment'].browse(result['res_id'])

    def _record(self, shipment, temperature, logger=None, delivery=None):
        """A transit reading of ``logger`` (or of ``delivery``)."""
        vals = {'shipment_id': shipment.id, 'temperature': temperature}
        if logger:
            vals['logger_id'] = logger.id
        if delivery:
            vals['delivery_id'] = delivery.id
        return self.env['pharma.shipment.temperature'].create(vals)

    # ------------------------------------------------------------------
    # Pre-loading checklist
    # ------------------------------------------------------------------
    def _start(self, shipment):
        """The checklist of the vehicle: the one Mark Ready started, or a new one."""
        current = shipment.checklist_id
        if current.state == 'in_progress' and current.vehicle_number == shipment.vehicle_number:
            return current
        return self.env['pharma.dispatch.checklist'].browse(
            shipment.action_start_checklist()['res_id'])

    def _answer(self, checklist, failing=(), readings=None):
        """Answer every check: yes, readings in range, text filled, photo
        added. Checks whose name contains a word in ``failing`` get No;
        ``readings`` maps the start of a check name to its reading."""
        for line in checklist.line_ids:
            vals = {}
            if line.check_type == 'yes_no':
                fail = any(word in line.name for word in failing)
                vals['answer'] = 'no' if fail else 'yes'
            elif line.check_type == 'numeric':
                value = next((v for k, v in (readings or {}).items()
                              if line.name.startswith(k)), None)
                vals['value_numeric'] = value if value is not None else \
                    (line.min_value + line.max_value) / 2
            else:
                vals['value_text'] = 'LOG-001'
            if line.photo_required:
                vals['photo'] = self.SIGNATURE
            line.write(vals)

    def _pass_checklist(self, shipment):
        checklist = self._start(shipment)
        self._answer(checklist)
        checklist.action_complete()
        self.assertEqual(checklist.state, 'passed')
        return checklist
