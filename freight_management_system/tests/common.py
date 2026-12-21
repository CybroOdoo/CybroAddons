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
#############################################################################
import base64
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import TransactionCase


def allow_booking(shipment):
    """Test fixture: a Stock Manager allowed booking this shipment before the customer accepts (the real flow is
    select -> customer accepts -> book; the tests of that flow do not use this helper)."""
    shipment = shipment.sudo()
    if not shipment.freight_book_override:
        shipment.write({
            'freight_book_override': True, 'freight_book_override_reason': "test fixture",
            'freight_book_override_by': shipment.env.uid, 'freight_book_override_date': fields.Datetime.now()})
    return shipment


def book_quote(quote):
    """Test fixture: book a carrier quote straight away (see ``allow_booking``)."""
    allow_booking(quote.freight_shipment_id)
    return quote.action_freight_book()


class FreightDgCase(TransactionCase):
    """Commodities (normal and dangerous), carriers and a shipment builder for the dangerous goods tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        Partner, Commodity = env['res.partner'], env['freight.commodity']
        Category = env['freight.commodity.category']
        cls.mode = {m.code: m for m in env['freight.transport.mode'].search([])}
        cls.normal_class = Category.create({'name': 'DG Test General'})
        cls.dg_class = Category.create({'name': 'DG Test Dangerous', 'is_hazardous': True})
        cls.furniture = Commodity.create({'name': 'DG Test Furniture', 'category_id': cls.normal_class.id,
                                          'weight': 10})
        cls.clothes = Commodity.create({'name': 'DG Test Clothes', 'category_id': cls.normal_class.id, 'weight': 1})
        cls.paint = Commodity.create({
            'name': 'DG Test Paint', 'category_id': cls.dg_class.id, 'un_number': 'UN1263',
            'proper_shipping_name': 'Paint', 'hazard_class': '3', 'packing_group': 'II', 'flash_point': 12.0})
        cls.solvent = Commodity.create({
            'name': 'DG Test Solvent', 'category_id': cls.dg_class.id, 'un_number': 'UN1993',
            'proper_shipping_name': 'Flammable liquid, n.o.s.', 'hazard_class': '3', 'packing_group': 'III'})
        cls.oxidizer = Commodity.create({
            'name': 'DG Test Oxidizer', 'category_id': cls.dg_class.id, 'un_number': 'UN1479',
            'proper_shipping_name': 'Oxidizing solid, n.o.s.', 'hazard_class': '5.1', 'packing_group': 'II'})
        cls.generic = Commodity.create({'name': 'DG Test Generic Hazmat', 'category_id': cls.dg_class.id, 'dg_generic': True})

        Partner.search([('is_freight_carrier', '=', True)]).is_freight_carrier = False
        cls.customer = Partner.create({'name': 'DG Customer', 'is_company': True})
        cls.factory = Partner.create({'name': 'DG Factory', 'city': 'Tiruppur'})
        cls.port = Partner.create({'name': 'DG Port', 'city': 'Chennai'})
        cls.hub = Partner.create({'name': 'DG Hub', 'city': 'Hamburg'})
        cls.depot = Partner.create({'name': 'DG Depot', 'city': 'Berlin'})
        cls.today = fields.Date.context_today(Partner)
        # the company is in India: a shipment leaving India is an export, one entering it an import
        env.company.partner_id.country_id = env.ref('base.in')

    @classmethod
    def _carrier(cls, name, modes=('ftl', 'ocean', 'air'), **vals):
        if vals.get('dg_approved'):  # an approved carrier always has its licence on file
            vals.setdefault('dg_license_number', 'DG-TEST')
            vals.setdefault('dg_license_expiry', fields.Date.add(cls.today, days=200))
            vals.setdefault('dg_license_file', base64.b64encode(b'licence').decode())
            vals.setdefault('dg_license_filename', 'licence.pdf')
        return cls.env['res.partner'].create({
            'name': name, 'is_freight_carrier': True, 'is_company': True,
            'freight_mode_ids': [Command.set([cls.mode[m].id for m in modes])],
            'freight_rating': 4.0, **vals})

    @classmethod
    def _shipment(cls, lines, mode='ftl', delivery=None):
        """A freight shipment with the given cargo: ``[(commodity, weight), ...]``."""
        Picking = cls.env['stock.picking']
        return Picking.browse(Picking.freight_console_save(False, {
            'customer_id': cls.customer.id, 'pickup_id': cls.factory.id,
            'delivery_id': (delivery or cls.depot).id, 'mode': mode, 'pickup_date': '2027-03-01 08:00:00',
            'cargo': [{'product_id': c.product_id.id, 'qty': 1, 'weight': w, 'volume': 1} for c, w in lines]}))

    def _dg(self, shipment, commodity):
        return shipment.move_ids.filtered(lambda m: m.freight_commodity_id == commodity)


def add_transport_doc(shipment):
    """Test fixture: the transport document the carrier issues (air waybill, bill of lading, lorry receipt...) for
    every mode of the shipment or of its legs."""
    from odoo.addons.freight_management_system.models.stock_picking import TRANSPORT_DOCS
    shipment = shipment.sudo()
    pdf = base64.b64encode(b'%PDF-1.4 transport document').decode()
    for mode in set(shipment.freight_leg_ids.mapped('mode') or [shipment.freight_mode]):
        field = TRANSPORT_DOCS.get(mode, (None,))[0]
        if field:
            shipment.write({field: pdf, field.replace('_file', '_filename'): 'transport.pdf'})
    return shipment


def move_to_stage(shipment, stage, carrier=None, transport_doc=True):
    """Test fixture: take a shipment (without legs) forward, one stage at a time, as a Stock Manager allowed to book
    before the customer accepts. It stops at the first stage that is refused (the error is for the test to catch).
    The carrier hands over its transport document at pickup (``transport_doc=False`` leaves it out)."""
    from odoo.addons.freight_management_system.models.stock_picking import STAGE_ORDER
    shipment = allow_booking(shipment)
    if not shipment.freight_carrier_id:
        shipment.freight_carrier_id = (carrier or shipment.env['res.partner'].search(
            [('is_freight_carrier', '=', True)], limit=1) or shipment.env['res.partner'].create(
            {'name': 'Fixture Carrier', 'is_freight_carrier': True})).id
    # the customer's papers are due before the pickup; the fixture is not about them (test_customer_docs is)
    with patch.object(type(shipment), '_freight_outstanding_customer_docs', return_value=[]):
        for step in STAGE_ORDER[STAGE_ORDER.index(shipment.freight_stage) + 1:STAGE_ORDER.index(stage) + 1]:
            if step in ('quoting', 'out_for_delivery'):
                continue
            shipment.write({'freight_stage': step})
            if step == 'picked_up' and transport_doc:
                add_transport_doc(shipment)
    return shipment
